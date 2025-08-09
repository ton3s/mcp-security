import json
import os
import sys
import time
from typing import Dict, Any
import uuid

sys.path.append('/opt/python')
from auth_utils import AuthUtils

auth_utils = AuthUtils()

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Converted from: register.policy.xml
    Implements the dynamic client registration endpoint for OAuth2 flow.
    
    Flow:
    1. MCP client sends a registration request with redirect URIs
    2. Store the registration information for later verification
    3. Generate and return client credentials with the provided redirect URIs
    """
    
    try:
        # Handle OPTIONS request for CORS
        if event.get('httpMethod') == 'OPTIONS':
            return {
                'statusCode': 200,
                'headers': {
                    'Access-Control-Allow-Origin': '*',
                    'Access-Control-Allow-Methods': 'POST, OPTIONS',
                    'Access-Control-Allow-Headers': 'Content-Type'
                }
            }
        
        # STEP 1: Extract client registration data from request
        body = event.get('body', '{}')
        if event.get('isBase64Encoded'):
            import base64
            body = base64.b64decode(body).decode('utf-8')
        
        try:
            request_data = json.loads(body)
        except json.JSONDecodeError:
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': 'invalid_request',
                    'error_description': 'Invalid JSON in request body'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Access-Control-Allow-Origin': '*'
                }
            }
        
        # Extract and validate registration parameters
        redirect_uris = request_data.get('redirect_uris', [])
        client_name = request_data.get('client_name', 'Unknown Application')
        client_uri = request_data.get('client_uri', '')
        logo_uri = request_data.get('logo_uri', '')
        contacts = request_data.get('contacts', [])
        tos_uri = request_data.get('tos_uri', '')
        policy_uri = request_data.get('policy_uri', '')
        software_id = request_data.get('software_id', '')
        software_version = request_data.get('software_version', '')
        
        # Validate required fields
        if not redirect_uris or not isinstance(redirect_uris, list):
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': 'invalid_request',
                    'error_description': 'redirect_uris is required and must be an array'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Access-Control-Allow-Origin': '*'
                }
            }
        
        # Validate redirect URIs
        for uri in redirect_uris:
            if not uri.startswith(('http://', 'https://')):
                return {
                    'statusCode': 400,
                    'body': json.dumps({
                        'error': 'invalid_redirect_uri',
                        'error_description': f'Invalid redirect URI: {uri}'
                    }),
                    'headers': {
                        'Content-Type': 'application/json',
                        'Access-Control-Allow-Origin': '*'
                    }
                }
        
        # STEP 2: Generate unique client ID
        unique_client_id = str(uuid.uuid4())
        
        # Generate client secret if needed (optional for public clients)
        client_secret = None
        token_endpoint_auth_method = request_data.get('token_endpoint_auth_method', 'none')
        
        if token_endpoint_auth_method == 'client_secret_post':
            client_secret = auth_utils.generate_code()
        
        # STEP 3: Store registration information
        current_time = int(time.time())
        
        client_info = {
            'client_id': unique_client_id,
            'client_name': client_name,
            'client_uri': client_uri,
            'redirect_uris': redirect_uris,
            'logo_uri': logo_uri,
            'contacts': contacts,
            'tos_uri': tos_uri,
            'policy_uri': policy_uri,
            'software_id': software_id,
            'software_version': software_version,
            'token_endpoint_auth_method': token_endpoint_auth_method,
            'created_at': current_time,
            'client_id_issued_at': current_time
        }
        
        if client_secret:
            client_info['client_secret'] = client_secret
            client_info['client_secret_expires_at'] = current_time + 31536000  # 1 year
        
        # Store client info in DynamoDB
        auth_utils.store_auth_data(
            f"ClientInfo-{unique_client_id}",
            client_info,
            ttl=31536000  # 1 year
        )
        
        # Also store for quick lookup by software_id if provided
        if software_id:
            auth_utils.store_auth_data(
                f"ClientBySoftware-{software_id}",
                {'client_id': unique_client_id},
                ttl=31536000
            )
        
        # STEP 4: Prepare response
        response_data = {
            'client_id': unique_client_id,
            'client_id_issued_at': current_time,
            'redirect_uris': redirect_uris,
            'client_name': client_name,
            'token_endpoint_auth_method': token_endpoint_auth_method
        }
        
        if client_uri:
            response_data['client_uri'] = client_uri
        
        if logo_uri:
            response_data['logo_uri'] = logo_uri
        
        if client_secret:
            response_data['client_secret'] = client_secret
            response_data['client_secret_expires_at'] = current_time + 31536000
        
        # Add registration management endpoints
        base_url = f"https://{event['headers'].get('host', os.environ.get('API_GATEWAY_URL'))}"
        response_data['registration_access_token'] = auth_utils.generate_code()
        response_data['registration_client_uri'] = f"{base_url}/register/{unique_client_id}"
        
        # Store registration access token
        auth_utils.store_auth_data(
            f"RegToken-{response_data['registration_access_token']}",
            {'client_id': unique_client_id},
            ttl=86400  # 24 hours
        )
        
        return {
            'statusCode': 201,  # 201 Created
            'body': json.dumps(response_data),
            'headers': {
                'Content-Type': 'application/json',
                'Access-Control-Allow-Origin': '*',
                'Cache-Control': 'no-store'
            }
        }
        
    except Exception as e:
        print(f"Error in register handler: {str(e)}")
        return {
            'statusCode': 500,
            'body': json.dumps({
                'error': 'server_error',
                'error_description': 'An internal error occurred during registration'
            }),
            'headers': {
                'Content-Type': 'application/json',
                'Access-Control-Allow-Origin': '*'
            }
        }