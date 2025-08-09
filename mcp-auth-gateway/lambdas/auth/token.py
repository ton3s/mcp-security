import json
import os
import sys
from typing import Dict, Any
from urllib.parse import parse_qs

sys.path.append('/opt/python')
from auth_utils import AuthUtils

auth_utils = AuthUtils()

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Converted from: token.policy.xml
    Implements the token endpoint for PKCE OAuth2 flow.
    
    Flow:
    1. MCP client sends token request with code and code_verifier
    2. Validate the code_verifier against the stored code_challenge
    3. Retrieve the cached access token and return it to the client
    """
    
    try:
        # STEP 1: Extract parameters from token request
        body = event.get('body', '')
        if event.get('isBase64Encoded'):
            import base64
            body = base64.b64decode(body).decode('utf-8')
        
        # Parse form-encoded body
        params = parse_qs(body)
        
        # Extract parameters
        mcp_confirmation_code = params.get('code', [''])[0]
        mcp_client_code_verifier = params.get('code_verifier', [''])[0]
        grant_type = params.get('grant_type', [''])[0]
        client_id = params.get('client_id', [''])[0]
        redirect_uri = params.get('redirect_uri', [''])[0]
        refresh_token = params.get('refresh_token', [''])[0] if 'refresh_token' in params else ''
        
        # Handle refresh token flow
        if grant_type == 'refresh_token':
            if not refresh_token:
                return {
                    'statusCode': 400,
                    'body': json.dumps({
                        'error': 'invalid_request',
                        'error_description': 'Missing refresh_token'
                    }),
                    'headers': {
                        'Content-Type': 'application/json',
                        'Access-Control-Allow-Origin': '*'
                    }
                }
            
            # Retrieve refresh token data
            refresh_data = auth_utils.get_auth_data(f"RefreshToken-{refresh_token}")
            if not refresh_data:
                return {
                    'statusCode': 401,
                    'body': json.dumps({
                        'error': 'invalid_grant',
                        'error_description': 'Invalid refresh token'
                    }),
                    'headers': {
                        'Content-Type': 'application/json',
                        'Access-Control-Allow-Origin': '*'
                    }
                }
            
            # Generate new access token
            new_session_id = auth_utils.generate_state()
            encrypted_session = auth_utils.encrypt_session(new_session_id)
            
            # Create JWT token
            access_token = auth_utils.create_jwt_token({
                'sub': refresh_data.get('client_id'),
                'client_id': refresh_data.get('client_id'),
                'scope': refresh_data.get('scope'),
                'resource': refresh_data.get('resource'),
                'session_id': new_session_id
            }, expires_in=3600)
            
            # Generate new refresh token
            new_refresh_token = auth_utils.generate_code()
            
            # Store new refresh token
            auth_utils.store_auth_data(
                f"RefreshToken-{new_refresh_token}",
                refresh_data,
                ttl=86400  # 24 hours
            )
            
            # Delete old refresh token
            auth_utils.delete_auth_data(f"RefreshToken-{refresh_token}")
            
            return {
                'statusCode': 200,
                'body': json.dumps({
                    'access_token': access_token,
                    'token_type': 'Bearer',
                    'expires_in': 3600,
                    'refresh_token': new_refresh_token,
                    'scope': refresh_data.get('scope')
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Access-Control-Allow-Origin': '*'
                }
            }
        
        # Validate authorization_code grant type
        if grant_type != 'authorization_code':
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': 'unsupported_grant_type',
                    'error_description': 'Only authorization_code and refresh_token grants are supported'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Access-Control-Allow-Origin': '*'
                }
            }
        
        # Validate required parameters
        if not all([mcp_confirmation_code, mcp_client_code_verifier, client_id, redirect_uri]):
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': 'invalid_request',
                    'error_description': 'Missing required parameters'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Access-Control-Allow-Origin': '*'
                }
            }
        
        # STEP 2: Retrieve stored MCP client data
        mcp_client_data = auth_utils.get_auth_data(f"McpClientAuthData-{mcp_confirmation_code}")
        
        if not mcp_client_data:
            return {
                'statusCode': 401,
                'body': json.dumps({
                    'error': 'invalid_grant',
                    'error_description': 'Invalid or expired authorization code'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Access-Control-Allow-Origin': '*'
                }
            }
        
        # Extract stored code challenge
        stored_code_challenge = mcp_client_data.get('mcp_client_code_challenge', '')
        stored_challenge_method = mcp_client_data.get('mcp_client_code_challenge_method', 'S256')
        stored_client_id = mcp_client_data.get('client_id', '')
        stored_redirect_uri = mcp_client_data.get('mcp_callback_redirect_uri', '')
        
        # STEP 3: Verify client credentials
        if client_id != stored_client_id or redirect_uri != stored_redirect_uri:
            return {
                'statusCode': 401,
                'body': json.dumps({
                    'error': 'invalid_client',
                    'error_description': 'Client authentication failed'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Access-Control-Allow-Origin': '*'
                }
            }
        
        # STEP 4: Verify code challenge
        if not auth_utils.verify_code_challenge(mcp_client_code_verifier, stored_code_challenge, stored_challenge_method):
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': 'invalid_grant',
                    'error_description': 'Code verifier does not match'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Access-Control-Allow-Origin': '*'
                }
            }
        
        # STEP 5: Verify client registration
        client_info = auth_utils.get_auth_data(f"ClientInfo-{client_id}")
        
        if not client_info:
            return {
                'statusCode': 401,
                'body': json.dumps({
                    'error': 'invalid_client',
                    'error_description': 'Client not found or redirect URI is invalid'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Access-Control-Allow-Origin': '*'
                }
            }
        
        # Verify redirect URI is registered
        registered_uris = client_info.get('redirect_uris', [])
        if redirect_uri not in registered_uris:
            return {
                'statusCode': 401,
                'body': json.dumps({
                    'error': 'invalid_client',
                    'error_description': 'Redirect URI not registered for this client'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Access-Control-Allow-Origin': '*'
                }
            }
        
        # STEP 6: Retrieve cached session token
        cached_session = auth_utils.get_auth_data(f"AccessToken-{mcp_confirmation_code}")
        
        if not cached_session:
            return {
                'statusCode': 401,
                'body': json.dumps({
                    'error': 'invalid_grant',
                    'error_description': 'Authorization code has not been validated'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Access-Control-Allow-Origin': '*'
                }
            }
        
        # Create JWT access token
        session_id = cached_session.get('session_id')
        access_token = auth_utils.create_jwt_token({
            'sub': client_id,
            'client_id': client_id,
            'scope': mcp_client_data.get('mcp_client_scope', 'openid profile email'),
            'resource': mcp_client_data.get('mcp_resource', ''),
            'session_id': session_id
        }, expires_in=3600)
        
        # Generate refresh token
        refresh_token = auth_utils.generate_code()
        
        # Store refresh token
        auth_utils.store_auth_data(
            f"RefreshToken-{refresh_token}",
            {
                'client_id': client_id,
                'scope': mcp_client_data.get('mcp_client_scope', 'openid profile email'),
                'resource': mcp_client_data.get('mcp_resource', ''),
                'session_id': session_id
            },
            ttl=86400  # 24 hours
        )
        
        # Clean up used authorization code
        auth_utils.delete_auth_data(f"McpClientAuthData-{mcp_confirmation_code}")
        auth_utils.delete_auth_data(f"AccessToken-{mcp_confirmation_code}")
        
        # STEP 7: Generate token response
        response_body = {
            'access_token': access_token,
            'token_type': 'Bearer',
            'expires_in': 3600,
            'refresh_token': refresh_token,
            'scope': mcp_client_data.get('mcp_client_scope', 'openid profile email')
        }
        
        return {
            'statusCode': 200,
            'body': json.dumps(response_body),
            'headers': {
                'Content-Type': 'application/json',
                'Access-Control-Allow-Origin': '*'
            }
        }
        
    except Exception as e:
        print(f"Error in token handler: {str(e)}")
        return {
            'statusCode': 500,
            'body': json.dumps({
                'error': 'server_error',
                'error_description': 'An internal error occurred'
            }),
            'headers': {
                'Content-Type': 'application/json',
                'Access-Control-Allow-Origin': '*'
            }
        }