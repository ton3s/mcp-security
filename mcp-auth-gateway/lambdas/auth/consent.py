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
    Handles client consent flow for MCP OAuth.
    Presents a consent page and processes user consent decisions.
    """
    
    try:
        method = event.get('httpMethod', 'GET')
        query_params = event.get('queryStringParameters', {}) or {}
        
        if method == 'GET':
            # Display consent page
            client_id = query_params.get('client_id', '')
            redirect_uri = query_params.get('redirect_uri', '')
            state = query_params.get('state', '')
            scope = query_params.get('scope', 'openid profile email')
            resource = query_params.get('resource', '')
            
            # Retrieve client information
            client_info = auth_utils.get_auth_data(f"ClientInfo-{client_id}")
            
            if not client_info:
                return {
                    'statusCode': 400,
                    'body': json.dumps({
                        'error': 'invalid_client',
                        'error_description': 'Client not found'
                    }),
                    'headers': {
                        'Content-Type': 'application/json'
                    }
                }
            
            # Generate HTML consent page
            html_content = f"""
<!DOCTYPE html>
<html>
<head>
    <title>Authorization Request</title>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            display: flex;
            justify-content: center;
            align-items: center;
            margin: 0;
            padding: 20px;
        }}
        .consent-container {{
            background: white;
            border-radius: 12px;
            box-shadow: 0 20px 60px rgba(0,0,0,0.3);
            max-width: 500px;
            width: 100%;
            padding: 40px;
        }}
        h1 {{
            color: #333;
            font-size: 28px;
            margin-bottom: 10px;
            text-align: center;
        }}
        .app-info {{
            text-align: center;
            margin-bottom: 30px;
            padding-bottom: 30px;
            border-bottom: 1px solid #e0e0e0;
        }}
        .app-name {{
            font-size: 20px;
            font-weight: 600;
            color: #667eea;
            margin-bottom: 10px;
        }}
        .app-uri {{
            color: #666;
            font-size: 14px;
        }}
        .permissions {{
            background: #f8f9fa;
            border-radius: 8px;
            padding: 20px;
            margin-bottom: 30px;
        }}
        .permissions h3 {{
            margin-top: 0;
            color: #333;
            font-size: 16px;
        }}
        .permissions ul {{
            margin: 10px 0 0 0;
            padding-left: 20px;
        }}
        .permissions li {{
            color: #666;
            margin: 8px 0;
            font-size: 14px;
        }}
        .resource-info {{
            background: #fff3cd;
            border: 1px solid #ffc107;
            border-radius: 8px;
            padding: 15px;
            margin-bottom: 20px;
        }}
        .resource-info strong {{
            color: #856404;
        }}
        .buttons {{
            display: flex;
            gap: 10px;
            justify-content: center;
        }}
        button {{
            padding: 12px 30px;
            border: none;
            border-radius: 6px;
            font-size: 16px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s;
            flex: 1;
        }}
        .approve {{
            background: #667eea;
            color: white;
        }}
        .approve:hover {{
            background: #5567d8;
            transform: translateY(-2px);
            box-shadow: 0 5px 15px rgba(102, 126, 234, 0.4);
        }}
        .deny {{
            background: #f8f9fa;
            color: #666;
            border: 1px solid #dee2e6;
        }}
        .deny:hover {{
            background: #e9ecef;
        }}
        .warning {{
            color: #856404;
            font-size: 12px;
            text-align: center;
            margin-top: 20px;
        }}
    </style>
</head>
<body>
    <div class="consent-container">
        <h1>Authorization Request</h1>
        
        <div class="app-info">
            <div class="app-name">{client_info.get('client_name', 'Unknown Application')}</div>
            {f'<div class="app-uri">{client_info.get("client_uri", "")}</div>' if client_info.get('client_uri') else ''}
        </div>
        
        <div class="permissions">
            <h3>This application is requesting permission to:</h3>
            <ul>
                {'<li>Access your basic profile information</li>' if 'profile' in scope else ''}
                {'<li>Access your email address</li>' if 'email' in scope else ''}
                {'<li>Access your OpenID identity</li>' if 'openid' in scope else ''}
                {'<li>Maintain access when you are offline</li>' if 'offline_access' in scope else ''}
            </ul>
        </div>
        
        {f'<div class="resource-info"><strong>Resource:</strong> {resource}</div>' if resource else ''}
        
        <form method="POST" action="/consent">
            <input type="hidden" name="client_id" value="{client_id}">
            <input type="hidden" name="redirect_uri" value="{redirect_uri}">
            <input type="hidden" name="state" value="{state}">
            <input type="hidden" name="scope" value="{scope}">
            <input type="hidden" name="resource" value="{resource}">
            
            <div class="buttons">
                <button type="submit" name="decision" value="approve" class="approve">Approve</button>
                <button type="submit" name="decision" value="deny" class="deny">Deny</button>
            </div>
        </form>
        
        <div class="warning">
            By approving, you allow this application to access your information as described above.
        </div>
    </div>
</body>
</html>
"""
            
            return {
                'statusCode': 200,
                'body': html_content,
                'headers': {
                    'Content-Type': 'text/html',
                    'Cache-Control': 'no-store'
                }
            }
        
        elif method == 'POST':
            # Process consent decision
            body = event.get('body', '')
            if event.get('isBase64Encoded'):
                import base64
                body = base64.b64decode(body).decode('utf-8')
            
            # Parse form data
            params = parse_qs(body)
            
            client_id = params.get('client_id', [''])[0]
            redirect_uri = params.get('redirect_uri', [''])[0]
            state = params.get('state', [''])[0]
            scope = params.get('scope', [''])[0]
            resource = params.get('resource', [''])[0]
            decision = params.get('decision', [''])[0]
            
            if decision == 'approve':
                # User approved - redirect back to authorize endpoint with consent
                auth_params = {
                    'client_id': client_id,
                    'redirect_uri': redirect_uri,
                    'state': state,
                    'scope': scope,
                    'resource': resource,
                    'consent': 'granted',
                    'response_type': 'code',
                    'code_challenge': query_params.get('code_challenge', ''),
                    'code_challenge_method': query_params.get('code_challenge_method', 'S256')
                }
                
                base_url = f"https://{event['headers'].get('host', os.environ.get('API_GATEWAY_URL'))}"
                redirect_url = f"{base_url}/authorize?{urlencode(auth_params)}"
                
                # Set consent cookie
                cookie_value = f"MCP_CLIENT_CONSENT_{client_id}=granted; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=2592000"
                
                return {
                    'statusCode': 302,
                    'headers': {
                        'Location': redirect_url,
                        'Set-Cookie': cookie_value
                    }
                }
            
            else:
                # User denied - redirect back to client with error
                error_params = {
                    'error': 'access_denied',
                    'error_description': 'User denied consent',
                    'state': state
                }
                
                redirect_url = f"{redirect_uri}?{urlencode(error_params)}"
                
                return {
                    'statusCode': 302,
                    'headers': {
                        'Location': redirect_url
                    }
                }
        
        else:
            return {
                'statusCode': 405,
                'body': json.dumps({
                    'error': 'method_not_allowed',
                    'error_description': f'Method {method} not allowed'
                }),
                'headers': {
                    'Content-Type': 'application/json'
                }
            }
        
    except Exception as e:
        print(f"Error in consent handler: {str(e)}")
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