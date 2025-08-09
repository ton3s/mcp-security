import json
import os
from typing import Dict, Any

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    MCP server metadata endpoint.
    Returns metadata about the MCP server including version and authorization servers.
    This endpoint should be publicly accessible (no auth required).
    """
    
    try:
        # Get the base URL from environment or headers
        base_url = f"https://{event['headers'].get('host', os.environ.get('API_GATEWAY_URL'))}"
        
        # MCP metadata as per specification
        metadata = {
            "mcp_version": "2024-11-05",
            "authorization_servers": [
                base_url  # Our OAuth server is at the same base URL
            ],
            "server_info": {
                "name": "hello-world-mcp",
                "version": "1.0.0",
                "description": "A secure MCP hello world server with OAuth/OIDC authentication"
            },
            "capabilities": {
                "tools": {
                    "supported": True,
                    "listChanged": True
                },
                "prompts": {
                    "supported": True,
                    "listChanged": True
                },
                "resources": {
                    "supported": True,
                    "subscribe": True,
                    "listChanged": True
                }
            },
            "security": {
                "oauth2": {
                    "required": True,
                    "flows": ["authorization_code"],
                    "pkce_required": True,
                    "code_challenge_methods": ["S256", "plain"]
                }
            },
            "endpoints": {
                "mcp": f"{base_url}/mcp",
                "authorization": f"{base_url}/authorize",
                "token": f"{base_url}/token",
                "registration": f"{base_url}/register"
            }
        }
        
        return {
            'statusCode': 200,
            'body': json.dumps(metadata, indent=2),
            'headers': {
                'Content-Type': 'application/json',
                'Access-Control-Allow-Origin': '*',
                'Cache-Control': 'public, max-age=3600'
            }
        }
        
    except Exception as e:
        print(f"Error in meta handler: {str(e)}")
        return {
            'statusCode': 500,
            'body': json.dumps({
                'error': 'server_error',
                'error_description': 'Failed to generate metadata'
            }),
            'headers': {
                'Content-Type': 'application/json'
            }
        }