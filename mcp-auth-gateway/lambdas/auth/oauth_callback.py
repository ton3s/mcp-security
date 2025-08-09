import json
import os
import sys
import requests
from typing import Dict, Any
from urllib.parse import urlencode

sys.path.append('/opt/python')
from auth_utils import AuthUtils

auth_utils = AuthUtils()

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Converted from: oauth-callback.policy.xml
    Implements the callback endpoint for PKCE OAuth2 flow with identity provider.
    
    Flow:
    1. Identity provider redirects to this endpoint with authorization code
    2. Exchange the authorization code for an access token
    3. Retrieve the stored MCP client data and generate a session key
    4. Redirect back to the MCP client with a confirmation code
    """
    
    try:
        # STEP 1: Extract authorization code and state from callback
        query_params = event.get('queryStringParameters', {}) or {}
        auth_code = query_params.get('code', '')
        idp_state = query_params.get('state', '')
        session_state = query_params.get('session_state', '')
        error = query_params.get('error', '')
        error_description = query_params.get('error_description', '')
        
        # Handle error from identity provider
        if error:
            # Retrieve MCP client data to get redirect URI
            state_data = auth_utils.get_auth_data(idp_state)
            if state_data:
                mcp_confirmation_code = state_data.get('mcp_confirmation_code')
                mcp_client_data = auth_utils.get_auth_data(f"McpClientAuthData-{mcp_confirmation_code}")
                if mcp_client_data:
                    redirect_uri = mcp_client_data.get('mcp_callback_redirect_uri', '')
                    mcp_state = mcp_client_data.get('mcp_client_state', '')
                    
                    error_params = {
                        'error': error,
                        'error_description': error_description,
                        'state': mcp_state
                    }
                    
                    return {
                        'statusCode': 302,
                        'headers': {
                            'Location': f"{redirect_uri}?{urlencode(error_params)}"
                        }
                    }
            
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': error,
                    'error_description': error_description
                }),
                'headers': {
                    'Content-Type': 'application/json'
                }
            }
        
        # Validate required parameters
        if not auth_code or not idp_state:
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': 'invalid_request',
                    'error_description': 'Missing authorization code or state'
                }),
                'headers': {
                    'Content-Type': 'application/json'
                }
            }
        
        # STEP 2: Retrieve stored PKCE code verifier
        verifier_data = auth_utils.get_auth_data(f"CodeVerifier-{idp_state}")
        
        if not verifier_data:
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': 'invalid_request',
                    'error_description': 'Invalid or expired state'
                }),
                'headers': {
                    'Content-Type': 'application/json'
                }
            }
        
        code_verifier = verifier_data.get('code_verifier', '')
        
        # STEP 3: Exchange authorization code for tokens with identity provider
        idp_type = os.environ.get('IDP_TYPE', 'generic')
        
        if idp_type == 'entra':
            # Microsoft Entra ID token exchange
            token_url = f"https://login.microsoftonline.com/{os.environ.get('IDP_TENANT_ID')}/oauth2/v2.0/token"
            
            # For Entra ID with federated identity credentials
            client_assertion_type = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
            
            # Get managed identity token for client assertion if configured
            if os.environ.get('USE_MANAGED_IDENTITY') == 'true':
                # This would use AWS IAM role federation with Entra ID
                # For simplicity, using client secret here
                token_data = {
                    'client_id': os.environ.get('IDP_CLIENT_ID'),
                    'client_secret': os.environ.get('IDP_CLIENT_SECRET', ''),
                    'grant_type': 'authorization_code',
                    'code': auth_code,
                    'redirect_uri': os.environ.get('OAUTH_CALLBACK_URI'),
                    'scope': os.environ.get('OAUTH_SCOPES', 'openid profile email'),
                    'code_verifier': code_verifier
                }
            else:
                token_data = {
                    'client_id': os.environ.get('IDP_CLIENT_ID'),
                    'client_secret': os.environ.get('IDP_CLIENT_SECRET', ''),
                    'grant_type': 'authorization_code',
                    'code': auth_code,
                    'redirect_uri': os.environ.get('OAUTH_CALLBACK_URI'),
                    'code_verifier': code_verifier
                }
        else:
            # Generic OAuth provider
            token_url = os.environ.get('IDP_TOKEN_ENDPOINT')
            token_data = {
                'client_id': os.environ.get('IDP_CLIENT_ID'),
                'client_secret': os.environ.get('IDP_CLIENT_SECRET', ''),
                'grant_type': 'authorization_code',
                'code': auth_code,
                'redirect_uri': os.environ.get('OAUTH_CALLBACK_URI'),
                'code_verifier': code_verifier
            }
        
        # Make token exchange request
        response = requests.post(
            token_url,
            data=token_data,
            headers={'Content-Type': 'application/x-www-form-urlencoded'}
        )
        
        if response.status_code != 200:
            print(f"Token exchange failed: {response.text}")
            return {
                'statusCode': 500,
                'body': json.dumps({
                    'error': 'token_exchange_failed',
                    'error_description': 'Failed to exchange authorization code for tokens'
                }),
                'headers': {
                    'Content-Type': 'application/json'
                }
            }
        
        idp_tokens = response.json()
        
        # STEP 4: Generate secure session token for MCP client
        session_id = auth_utils.generate_state()
        encrypted_session = auth_utils.encrypt_session(session_id)
        
        # STEP 5: Lookup MCP client redirect URI stored during authorization
        state_data = auth_utils.get_auth_data(idp_state)
        if not state_data:
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': 'invalid_request',
                    'error_description': 'State data not found'
                }),
                'headers': {
                    'Content-Type': 'application/json'
                }
            }
        
        mcp_confirmation_code = state_data.get('mcp_confirmation_code')
        mcp_client_data = auth_utils.get_auth_data(f"McpClientAuthData-{mcp_confirmation_code}")
        
        if not mcp_client_data:
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': 'invalid_request',
                    'error_description': 'MCP client data not found'
                }),
                'headers': {
                    'Content-Type': 'application/json'
                }
            }
        
        # Extract MCP client state and callback URI
        mcp_state = mcp_client_data.get('mcp_client_state', '')
        callback_redirect_uri = mcp_client_data.get('mcp_callback_redirect_uri', '')
        
        # STEP 6: Store the encrypted session key and IDP tokens
        auth_utils.store_auth_data(
            f"AccessToken-{mcp_confirmation_code}",
            {
                'encrypted_session': encrypted_session,
                'session_id': session_id
            },
            ttl=3600
        )
        
        # Store IDP tokens for potential use
        auth_utils.store_auth_data(
            f"IdpToken-{session_id}",
            idp_tokens,
            ttl=3600
        )
        
        # Clean up temporary state data
        auth_utils.delete_auth_data(f"CodeVerifier-{idp_state}")
        auth_utils.delete_auth_data(idp_state)
        
        # STEP 7: Redirect back to MCP client with confirmation code
        redirect_params = {
            'code': mcp_confirmation_code,
            'state': mcp_state
        }
        
        if session_state:
            redirect_params['state_session'] = session_state
        
        redirect_url = f"{callback_redirect_uri}?{urlencode(redirect_params)}"
        
        return {
            'statusCode': 302,
            'headers': {
                'Location': redirect_url
            }
        }
        
    except Exception as e:
        print(f"Error in oauth_callback handler: {str(e)}")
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