import json
import os
from typing import Dict, Any

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Converted from: oauthmetadata-get.policy.xml
    Implements the OpenID Connect and OAuth 2.0 discovery endpoints.
    Handles both /.well-known/oauth-authorization-server and /.well-known/openid-configuration
    """
    
    path = event.get('path', '')
    base_url = f"https://{event['headers'].get('host', os.environ.get('API_GATEWAY_URL'))}"
    
    # Base metadata that's common to both endpoints
    metadata = {
        "issuer": base_url,
        "authorization_endpoint": f"{base_url}/authorize",
        "token_endpoint": f"{base_url}/token",
        "registration_endpoint": f"{base_url}/register",
        "response_types_supported": ["code"],
        "code_challenge_methods_supported": ["S256", "plain"],
        "token_endpoint_auth_methods_supported": ["none", "client_secret_post"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "service_documentation": "https://modelcontextprotocol.io/specification"
    }
    
    # Add OpenID-specific metadata if this is the OpenID configuration endpoint
    if 'openid-configuration' in path:
        metadata.update({
            "userinfo_endpoint": f"{base_url}/userinfo",
            "jwks_uri": f"{base_url}/.well-known/jwks.json",
            "scopes_supported": ["openid", "profile", "email", "offline_access"],
            "response_modes_supported": ["query", "fragment"],
            "subject_types_supported": ["public"],
            "id_token_signing_alg_values_supported": ["RS256", "HS256"],
            "claims_supported": [
                "sub", "iss", "aud", "exp", "iat",
                "email", "email_verified", "name",
                "preferred_username", "picture"
            ],
            "request_parameter_supported": True,
            "request_uri_parameter_supported": False
        })
    
    # Add revocation endpoint if configured
    if os.environ.get('ENABLE_TOKEN_REVOCATION') == 'true':
        metadata["revocation_endpoint"] = f"{base_url}/revoke"
        metadata["revocation_endpoint_auth_methods_supported"] = ["client_secret_post", "none"]
    
    # Add introspection endpoint if configured
    if os.environ.get('ENABLE_TOKEN_INTROSPECTION') == 'true':
        metadata["introspection_endpoint"] = f"{base_url}/introspect"
        metadata["introspection_endpoint_auth_methods_supported"] = ["client_secret_post", "bearer"]
    
    # Add MCP-specific extensions
    metadata["mcp_version"] = "2024-11-05"
    metadata["mcp_features_supported"] = ["resource_parameter", "pkce_required"]
    
    return {
        'statusCode': 200,
        'body': json.dumps(metadata, indent=2),
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Cache-Control': 'public, max-age=3600'
        }
    }