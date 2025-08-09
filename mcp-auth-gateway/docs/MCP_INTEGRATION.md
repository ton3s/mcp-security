# MCP Integration Guide

This guide explains how to integrate MCP clients with the OAuth/OIDC Authentication Gateway, with specific focus on GitHub Copilot and other MCP-compliant clients.

## Table of Contents

1. [MCP Protocol Overview](#mcp-protocol-overview)
2. [Authentication Flow](#authentication-flow)
3. [GitHub Copilot Integration](#github-copilot-integration)
4. [Generic MCP Client Integration](#generic-mcp-client-integration)
5. [Testing Your Integration](#testing-your-integration)
6. [Troubleshooting](#troubleshooting)

## MCP Protocol Overview

The Model Context Protocol (MCP) version 2024-11-05 requires:

- **OAuth 2.0 Authorization**: Authorization code flow with PKCE
- **Resource Parameter**: Identifies the specific MCP server
- **WWW-Authenticate Headers**: On 401 responses
- **Metadata Discovery**: Server capabilities and auth requirements

### Required Endpoints

Your MCP client must interact with these endpoints:

1. **Server Metadata**: `/mcp/meta` - Get server information (public)
2. **Authorization**: `/authorize` - Start OAuth flow
3. **Token Exchange**: `/token` - Exchange code for tokens
4. **MCP Server**: `/mcp` - Main server endpoint (protected)

## Authentication Flow

### Step 1: Client Registration

Register your MCP client to obtain credentials:

```bash
curl -X POST https://your-gateway.com/register \
  -H "Content-Type: application/json" \
  -d '{
    "client_name": "Your MCP Client",
    "redirect_uris": ["your-app://callback"],
    "token_endpoint_auth_method": "none"
  }'
```

Response:
```json
{
  "client_id": "uuid-client-id",
  "client_name": "Your MCP Client",
  "redirect_uris": ["your-app://callback"]
}
```

### Step 2: Generate PKCE Parameters

```python
import secrets
import hashlib
import base64

# Generate code verifier (43-128 characters)
code_verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode('utf-8').rstrip('=')

# Generate code challenge (S256 method)
challenge = hashlib.sha256(code_verifier.encode('utf-8')).digest()
code_challenge = base64.urlsafe_b64encode(challenge).decode('utf-8').rstrip('=')
```

### Step 3: Authorization Request

Build the authorization URL:

```python
import urllib.parse

params = {
    'response_type': 'code',
    'client_id': 'your-client-id',
    'redirect_uri': 'your-app://callback',
    'scope': 'openid profile email',
    'state': secrets.token_urlsafe(16),
    'code_challenge': code_challenge,
    'code_challenge_method': 'S256',
    'resource': 'https://your-gateway.com/mcp'  # MCP server identifier
}

auth_url = f"https://your-gateway.com/authorize?{urllib.parse.urlencode(params)}"
```

### Step 4: Handle Callback

After user authorization, handle the callback:

```python
# Extract from callback URL
authorization_code = request.args.get('code')
state = request.args.get('state')

# Verify state matches what you sent
if state != stored_state:
    raise SecurityError("State mismatch")
```

### Step 5: Token Exchange

Exchange the authorization code for tokens:

```python
import requests

token_response = requests.post(
    'https://your-gateway.com/token',
    data={
        'grant_type': 'authorization_code',
        'code': authorization_code,
        'redirect_uri': 'your-app://callback',
        'client_id': 'your-client-id',
        'code_verifier': code_verifier
    },
    headers={'Content-Type': 'application/x-www-form-urlencoded'}
)

tokens = token_response.json()
access_token = tokens['access_token']
refresh_token = tokens['refresh_token']
```

### Step 6: Access MCP Server

Use the access token to call MCP endpoints:

```python
mcp_response = requests.post(
    'https://your-gateway.com/mcp',
    json={
        'jsonrpc': '2.0',
        'id': 1,
        'method': 'initialize',
        'params': {
            'protocolVersion': '2024-11-05',
            'capabilities': {}
        }
    },
    headers={
        'Authorization': f'Bearer {access_token}',
        'Content-Type': 'application/json'
    }
)
```

## GitHub Copilot Integration

### VSCode Configuration

1. **Install GitHub Copilot Extension**
   - Ensure you have the latest version with MCP support

2. **Configure MCP Servers**

Add to your VSCode `settings.json`:

```json
{
  "github.copilot.mcp.enabled": true,
  "github.copilot.mcp.servers": [
    {
      "id": "your-mcp-server",
      "name": "Your MCP Server",
      "endpoint": "https://your-gateway.com/mcp",
      "metadataUrl": "https://your-gateway.com/mcp/meta",
      "authentication": {
        "type": "oauth2",
        "flow": "authorization_code",
        "authorizationUrl": "https://your-gateway.com/authorize",
        "tokenUrl": "https://your-gateway.com/token",
        "registrationUrl": "https://your-gateway.com/register",
        "clientId": "github-copilot-client-id",
        "scopes": ["openid", "profile", "email"],
        "pkce": {
          "required": true,
          "codeChallengeMethod": "S256"
        },
        "resource": "https://your-gateway.com/mcp"
      },
      "capabilities": {
        "tools": {
          "enabled": true,
          "autoDiscover": true
        },
        "prompts": {
          "enabled": true
        },
        "resources": {
          "enabled": true
        }
      }
    }
  ]
}
```

3. **Register Copilot Client**

Run this once to register GitHub Copilot:

```bash
curl -X POST https://your-gateway.com/register \
  -H "Content-Type: application/json" \
  -d '{
    "client_name": "GitHub Copilot",
    "redirect_uris": [
      "vscode://github.copilot-mcp/callback",
      "http://localhost:54321/callback"
    ],
    "software_id": "github-copilot-mcp",
    "software_version": "1.0.0"
  }'
```

### Using MCP in Copilot

Once configured, you can use MCP tools in Copilot:

```python
# @copilot use tool hello from your-mcp-server
# This will invoke the 'hello' tool from your MCP server

# @copilot list tools from your-mcp-server
# This will list all available tools
```

## Generic MCP Client Integration

### JavaScript/TypeScript Client

```typescript
import { MCPClient } from '@modelcontextprotocol/client';

class SecureMCPClient {
  private accessToken: string;
  private refreshToken: string;
  private clientId: string;
  private gateway: string;
  
  constructor(gateway: string, clientId: string) {
    this.gateway = gateway;
    this.clientId = clientId;
  }
  
  async authenticate(): Promise<void> {
    // Generate PKCE parameters
    const codeVerifier = this.generateCodeVerifier();
    const codeChallenge = await this.generateCodeChallenge(codeVerifier);
    
    // Build auth URL
    const params = new URLSearchParams({
      response_type: 'code',
      client_id: this.clientId,
      redirect_uri: 'app://callback',
      scope: 'openid profile email',
      state: this.generateState(),
      code_challenge: codeChallenge,
      code_challenge_method: 'S256',
      resource: `${this.gateway}/mcp`
    });
    
    // Open browser for authorization
    const authUrl = `${this.gateway}/authorize?${params}`;
    // ... handle browser flow ...
    
    // Exchange code for token
    const tokens = await this.exchangeCode(authCode, codeVerifier);
    this.accessToken = tokens.access_token;
    this.refreshToken = tokens.refresh_token;
  }
  
  async callMCP(method: string, params: any): Promise<any> {
    const response = await fetch(`${this.gateway}/mcp`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${this.accessToken}`,
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        jsonrpc: '2.0',
        id: Date.now(),
        method,
        params
      })
    });
    
    if (response.status === 401) {
      // Token expired, refresh
      await this.refreshAccessToken();
      return this.callMCP(method, params);
    }
    
    return response.json();
  }
  
  async refreshAccessToken(): Promise<void> {
    const response = await fetch(`${this.gateway}/token`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded'
      },
      body: new URLSearchParams({
        grant_type: 'refresh_token',
        refresh_token: this.refreshToken,
        client_id: this.clientId
      })
    });
    
    const tokens = await response.json();
    this.accessToken = tokens.access_token;
    this.refreshToken = tokens.refresh_token;
  }
}
```

### Python Client

```python
import requests
import secrets
import hashlib
import base64
from typing import Dict, Any

class MCPClient:
    def __init__(self, gateway_url: str, client_id: str):
        self.gateway_url = gateway_url
        self.client_id = client_id
        self.access_token = None
        self.refresh_token = None
        
    def authenticate(self, redirect_uri: str) -> str:
        """Generate authorization URL for user authentication"""
        self.code_verifier = base64.urlsafe_b64encode(
            secrets.token_bytes(32)
        ).decode('utf-8').rstrip('=')
        
        challenge = hashlib.sha256(self.code_verifier.encode()).digest()
        code_challenge = base64.urlsafe_b64encode(challenge).decode('utf-8').rstrip('=')
        
        params = {
            'response_type': 'code',
            'client_id': self.client_id,
            'redirect_uri': redirect_uri,
            'scope': 'openid profile email',
            'state': secrets.token_urlsafe(16),
            'code_challenge': code_challenge,
            'code_challenge_method': 'S256',
            'resource': f'{self.gateway_url}/mcp'
        }
        
        return f"{self.gateway_url}/authorize?" + urllib.parse.urlencode(params)
    
    def exchange_code(self, code: str, redirect_uri: str) -> None:
        """Exchange authorization code for tokens"""
        response = requests.post(
            f'{self.gateway_url}/token',
            data={
                'grant_type': 'authorization_code',
                'code': code,
                'redirect_uri': redirect_uri,
                'client_id': self.client_id,
                'code_verifier': self.code_verifier
            }
        )
        
        tokens = response.json()
        self.access_token = tokens['access_token']
        self.refresh_token = tokens['refresh_token']
    
    def call_mcp(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Call MCP server method"""
        response = requests.post(
            f'{self.gateway_url}/mcp',
            json={
                'jsonrpc': '2.0',
                'id': 1,
                'method': method,
                'params': params
            },
            headers={
                'Authorization': f'Bearer {self.access_token}',
                'Content-Type': 'application/json'
            }
        )
        
        if response.status_code == 401:
            self.refresh_tokens()
            return self.call_mcp(method, params)
        
        return response.json()
    
    def refresh_tokens(self) -> None:
        """Refresh access token"""
        response = requests.post(
            f'{self.gateway_url}/token',
            data={
                'grant_type': 'refresh_token',
                'refresh_token': self.refresh_token,
                'client_id': self.client_id
            }
        )
        
        tokens = response.json()
        self.access_token = tokens['access_token']
        self.refresh_token = tokens.get('refresh_token', self.refresh_token)
```

## Testing Your Integration

### 1. Test Server Discovery

```bash
# Get server metadata (no auth required)
curl https://your-gateway.com/mcp/meta | jq .

# Expected response
{
  "mcp_version": "2024-11-05",
  "authorization_servers": ["https://your-gateway.com"],
  "server_info": {
    "name": "hello-world-mcp",
    "version": "1.0.0"
  }
}
```

### 2. Test OAuth Flow

```bash
# Use the provided test script
./tests/test_oauth_flow.sh
```

### 3. Test MCP Operations

```python
# Initialize session
client = MCPClient('https://your-gateway.com', 'your-client-id')
client.authenticate('app://callback')

# Initialize MCP
response = client.call_mcp('initialize', {
    'protocolVersion': '2024-11-05',
    'capabilities': {}
})

# List tools
tools = client.call_mcp('tools/list', {})
print(f"Available tools: {tools}")

# Call a tool
result = client.call_mcp('tools/call', {
    'name': 'hello',
    'arguments': {'name': 'World'}
})
```

## Troubleshooting

### Common Issues

#### 1. Invalid Code Challenge

**Error**: `code_verifier does not match`

**Solution**: Ensure you're using the same code_verifier that generated the code_challenge:
- Use S256 method (SHA256 + base64url)
- Remove padding from base64 encoding
- Use URL-safe base64 encoding

#### 2. WWW-Authenticate Header Missing

**Error**: MCP client expects WWW-Authenticate header on 401

**Solution**: The gateway automatically adds this header. Check:
```bash
curl -I -X POST https://your-gateway.com/mcp
# Should see: WWW-Authenticate: Bearer realm="..."
```

#### 3. Token Expiration

**Error**: 401 Unauthorized after some time

**Solution**: Implement automatic token refresh:
```python
if response.status_code == 401:
    refresh_token()
    retry_request()
```

#### 4. CORS Issues (Browser Clients)

**Error**: CORS policy blocks request

**Solution**: The gateway includes CORS headers. For development:
- Use proxy server
- Configure browser to disable CORS
- Ensure redirect_uri is registered

#### 5. MCP Protocol Errors

**Error**: Invalid JSON-RPC request

**Solution**: Ensure proper format:
```json
{
  "jsonrpc": "2.0",
  "id": 1,  // Required for request-response
  "method": "method_name",
  "params": {}  // Can be object or array
}
```

### Debug Tips

1. **Enable Debug Logging**:
```json
{
  "github.copilot.mcp.debug": true
}
```

2. **Check Token Claims**:
```bash
# Decode JWT token (remove signature)
echo $ACCESS_TOKEN | cut -d. -f2 | base64 -d | jq .
```

3. **Monitor API Gateway Logs**:
```bash
aws logs tail /aws/apigateway/mcp-auth-gateway --follow
```

4. **Test with curl**:
```bash
# Test each step individually
curl -v https://your-gateway.com/.well-known/oauth-authorization-server
```

## Best Practices

1. **Store Tokens Securely**:
   - Use secure storage (Keychain, Credential Manager)
   - Never log tokens
   - Implement token rotation

2. **Handle Errors Gracefully**:
   - Implement exponential backoff
   - Provide user-friendly error messages
   - Log errors for debugging

3. **Optimize Performance**:
   - Cache server metadata
   - Reuse HTTP connections
   - Batch MCP requests when possible

4. **Security Considerations**:
   - Always use HTTPS
   - Validate state parameter
   - Implement PKCE correctly
   - Refresh tokens before expiry

## Additional Resources

- [MCP Specification](https://modelcontextprotocol.io/specification)
- [OAuth 2.0 RFC](https://datatracker.ietf.org/doc/html/rfc6749)
- [PKCE RFC](https://datatracker.ietf.org/doc/html/rfc7636)
- [GitHub Copilot Docs](https://docs.github.com/en/copilot)