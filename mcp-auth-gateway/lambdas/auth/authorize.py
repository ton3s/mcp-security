import json
import os
import sys
from typing import Dict, Any
from urllib.parse import urlencode, parse_qs

sys.path.append('/opt/python')
from auth_utils import AuthUtils

auth_utils = AuthUtils()

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Converted from: authorize.policy.xml
    Implements the authorization endpoint for PKCE OAuth2 flow.
    
    Flow:
    1. MCP client calls this endpoint with code_challenge and code_challenge_method
    2. Generate code verifier and challenge for identity provider
    3. Generate confirmation code to return to MCP client later
    4. Redirect user to identity provider login page
    5. After authentication, provider redirects to callback endpoint
    """
    
    try:
        # Extract query parameters
        query_params = event.get('queryStringParameters', {}) or {}
        headers = event.get('headers', {})
        
        # STEP 1: Retrieve PKCE parameters from MCP Client request
        mcp_code_challenge = query_params.get('code_challenge', '')
        mcp_code_challenge_method = query_params.get('code_challenge_method', 'S256')
        
        # STEP 2: Extract client ID and check if consent is required
        client_id = query_params.get('client_id', '')
        redirect_uri = query_params.get('redirect_uri', '')
        consent_status = query_params.get('consent', '')
        current_state = query_params.get('state', '')
        scope = query_params.get('scope', 'openid profile email')
        resource = query_params.get('resource', '')  # MCP server identification
        
        # Validate required parameters
        if not all([client_id, redirect_uri, mcp_code_challenge]):
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': 'invalid_request',
                    'error_description': 'Missing required parameters'
                }),
                'headers': {
                    'Content-Type': 'application/json'
                }
            }
        
        # Check for consent cookie
        cookie_header = headers.get('cookie', headers.get('Cookie', ''))
        consent_cookie_name = f'MCP_CLIENT_CONSENT_{client_id}'
        consent_granted = consent_status == 'granted'
        
        if cookie_header:
            cookies = dict(c.strip().split('=', 1) for c in cookie_header.split(';') if '=' in c)
            consent_granted = consent_granted or cookies.get(consent_cookie_name) == 'granted'
        
        # Check if client has been consented
        if not consent_granted:
            # Redirect to consent page
            base_url = f"https://{event['headers'].get('host', os.environ.get('API_GATEWAY_URL'))}"
            consent_params = {
                'client_id': client_id,
                'redirect_uri': redirect_uri,
                'state': current_state,
                'scope': scope,
                'resource': resource
            }
            consent_url = f"{base_url}/consent?{urlencode(consent_params)}"
            
            return {
                'statusCode': 302,
                'headers': {
                    'Location': consent_url
                }
            }
        
        # STEP 3: Generate PKCE parameters for identity provider
        code_verifier = auth_utils.generate_state()  # Random string for verifier
        code_challenge = auth_utils.generate_code_challenge(code_verifier)
        code_challenge_method = 'S256'
        
        # STEP 4: Construct authorization URL for identity provider
        idp_tenant_id = os.environ.get('IDP_TENANT_ID', '')
        idp_client_id = os.environ.get('IDP_CLIENT_ID', '')
        oauth_callback_uri = os.environ.get('OAUTH_CALLBACK_URI', '')
        oauth_scopes = os.environ.get('OAUTH_SCOPES', 'openid profile email')
        
        # Generate state for IDP
        idp_state = auth_utils.generate_state()
        
        # Build authorization URL
        auth_params = {
            'response_type': 'code',
            'client_id': idp_client_id,
            'code_challenge': code_challenge,
            'code_challenge_method': code_challenge_method,
            'redirect_uri': oauth_callback_uri,
            'scope': oauth_scopes,
            'state': idp_state
        }
        
        if os.environ.get('IDP_TYPE') == 'entra':
            auth_url = f"https://login.microsoftonline.com/{idp_tenant_id}/oauth2/v2.0/authorize?{urlencode(auth_params)}"
        else:
            # Generic OAuth provider
            auth_url = f"{os.environ.get('IDP_AUTH_ENDPOINT')}?{urlencode(auth_params)}"
        
        # STEP 5: Store authentication data for use in callback
        mcp_confirmation_code = auth_utils.generate_code()
        
        # Store code verifier for token exchange
        auth_utils.store_auth_data(
            f"CodeVerifier-{idp_state}",
            {'code_verifier': code_verifier},
            ttl=3600
        )
        
        # Map state to MCP confirmation code
        auth_utils.store_auth_data(
            idp_state,
            {'mcp_confirmation_code': mcp_confirmation_code},
            ttl=3600
        )
        
        # Store MCP client PKCE data and state for verification during token exchange
        auth_utils.store_auth_data(
            f"McpClientAuthData-{mcp_confirmation_code}",
            {
                'mcp_client_code_challenge': mcp_code_challenge,
                'mcp_client_code_challenge_method': mcp_code_challenge_method,
                'mcp_client_state': current_state,
                'mcp_client_scope': scope,
                'mcp_callback_redirect_uri': redirect_uri,
                'mcp_resource': resource,
                'client_id': client_id
            },
            ttl=3600
        )
        
        # Return redirect to identity provider
        return {
            'statusCode': 302,
            'headers': {
                'Location': auth_url
            }
        }
        
    except Exception as e:
        print(f"Error in authorize handler: {str(e)}")
        return {
            'statusCode': 500,
            'body': json.dumps({
                'error': 'server_error',
                'error_description': 'An internal error occurred'
            }),
            'headers': {
                'Content-Type': 'application/json'
            }
        }