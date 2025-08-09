# MCP OAuth/OIDC Authentication Gateway for AWS

A production-ready OAuth 2.0 + OIDC authentication gateway for securing MCP (Model Context Protocol) servers on AWS. This solution converts Azure APIM policies to AWS Lambda functions and provides full compatibility with GitHub Copilot and other MCP clients.

## Features

- **Full OAuth 2.0 + OIDC Support**: Authorization code flow with PKCE (S256 method)
- **MCP Protocol Compliance**: Implements MCP specification 2024-11-05
- **GitHub Copilot Compatible**: Tested integration with GitHub Copilot's MCP client
- **Multi-Platform Support**: Secure MCP servers on Lambda, ECS, EKS, or EC2
- **Dynamic Client Registration**: RFC 7591 compliant client registration
- **Token Management**: Access tokens, refresh tokens, and token validation
- **User Consent Flow**: Built-in consent UI for authorization
- **Terraform Deployment**: Complete Infrastructure as Code
- **Azure APIM Migration**: Converted policies to AWS Lambda functions

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│ MCP Client  │────▶│ API Gateway  │────▶│   Lambda    │
│  (Copilot)  │     │              │     │   Auth      │
└─────────────┘     └──────────────┘     └─────────────┘
                            │                     │
                            ▼                     ▼
                    ┌──────────────┐     ┌─────────────┐
                    │   Lambda     │     │  DynamoDB   │
                    │ MCP Server   │     │   Storage   │
                    └──────────────┘     └─────────────┘
```

## Quick Start

### Prerequisites

- AWS Account with appropriate permissions
- Terraform >= 1.0
- Python 3.12
- AWS CLI configured
- jq (for testing scripts)

### 1. Clone the Repository

```bash
git clone <repository-url>
cd mcp-auth-gateway
```

### 2. Configure Terraform Variables

Create a `terraform.tfvars` file:

```hcl
aws_region        = "us-east-1"
environment       = "dev"
idp_type         = "entra"  # or "google", "github", "generic"
idp_client_id    = "your-idp-client-id"
idp_client_secret = "your-idp-client-secret"
idp_tenant_id    = "your-tenant-id"  # For Azure Entra ID
```

### 3. Deploy with Terraform

```bash
cd terraform
terraform init
terraform plan
terraform apply
```

### 4. Test the Deployment

```bash
# Set the API Gateway URL
export API_GATEWAY_URL=$(terraform output -raw api_gateway_url)

# Run OAuth flow tests
cd ../tests
chmod +x test_oauth_flow.sh
./test_oauth_flow.sh

# Test GitHub Copilot integration
chmod +x test_github_copilot.sh
./test_github_copilot.sh
```

## OAuth Endpoints

After deployment, the following endpoints are available:

- **Authorization**: `{api_gateway_url}/authorize`
- **Token**: `{api_gateway_url}/token`
- **Registration**: `{api_gateway_url}/register`
- **Metadata**: `{api_gateway_url}/.well-known/oauth-authorization-server`
- **OpenID Config**: `{api_gateway_url}/.well-known/openid-configuration`
- **Consent**: `{api_gateway_url}/consent`

## MCP Endpoints

- **Server Metadata**: `{api_gateway_url}/mcp/meta`
- **MCP Server**: `{api_gateway_url}/mcp` (protected)

## GitHub Copilot Integration

### 1. Register Copilot as Client

```bash
curl -X POST {api_gateway_url}/register \
  -H "Content-Type: application/json" \
  -d '{
    "client_name": "GitHub Copilot",
    "redirect_uris": ["vscode://github.copilot-mcp/callback"],
    "token_endpoint_auth_method": "none"
  }'
```

### 2. Configure VSCode

Add to your VSCode settings:

```json
{
  "github.copilot.mcp.servers": [
    {
      "id": "hello-world-mcp",
      "endpoint": "{api_gateway_url}/mcp",
      "authentication": {
        "type": "oauth2",
        "authorizationUrl": "{api_gateway_url}/authorize",
        "tokenUrl": "{api_gateway_url}/token",
        "clientId": "{client_id_from_registration}",
        "scopes": ["openid", "profile", "email"],
        "pkce": true
      }
    }
  ]
}
```

## MCP Protocol Implementation

The included hello world MCP server implements:

- **Tools**: `hello`, `get_time`, `echo`
- **Prompts**: `greeting`, `story`
- **Resources**: File and API resources
- **Full JSON-RPC 2.0 compliance**

### Example MCP Request

```bash
# Get access token first (see OAuth flow)
ACCESS_TOKEN="your-access-token"

# Initialize MCP session
curl -X POST {api_gateway_url}/mcp \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
      "protocolVersion": "2024-11-05",
      "capabilities": {}
    }
  }'

# List available tools
curl -X POST {api_gateway_url}/mcp \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": 2,
    "method": "tools/list",
    "params": {}
  }'
```

## Security Features

- **PKCE Required**: Protects against authorization code interception
- **JWT Tokens**: Signed tokens with configurable expiration
- **Encrypted Sessions**: AES-256 encryption for session data
- **AWS Secrets Manager**: Secure storage of encryption keys
- **DynamoDB TTL**: Automatic cleanup of expired auth data
- **API Gateway Authorizer**: Token validation on every request
- **CORS Support**: Configurable cross-origin resource sharing

## Customization

### Adding Identity Providers

Edit `terraform.tfvars`:

```hcl
idp_type = "generic"
idp_auth_endpoint = "https://oauth.provider.com/authorize"
idp_token_endpoint = "https://oauth.provider.com/token"
```

### Modifying Token Expiration

```hcl
token_expiry_seconds = 3600          # 1 hour
refresh_token_expiry_seconds = 86400 # 24 hours
```

### Adding New MCP Servers

1. Create new Lambda function in `lambdas/mcp/`
2. Add to Terraform configuration
3. Configure routing in API Gateway

## Monitoring

- **CloudWatch Logs**: All Lambda functions log to CloudWatch
- **X-Ray Tracing**: Optional distributed tracing
- **API Gateway Metrics**: Request count, latency, errors
- **DynamoDB Metrics**: Read/write capacity, throttles

## Troubleshooting

### Common Issues

1. **401 Unauthorized**: Check token expiration and validation
2. **CORS Errors**: Verify allowed origins in API Gateway
3. **Token Exchange Fails**: Ensure PKCE parameters match
4. **MCP Server Unreachable**: Check Lambda permissions and VPC config

### Debug Mode

Enable debug logging:

```bash
export DEBUG=true
terraform apply -var="enable_api_gateway_logging=true"
```

## Cost Optimization

- **Lambda**: Pay per invocation, ~$0.20 per million requests
- **API Gateway**: $3.50 per million API calls
- **DynamoDB**: On-demand pricing, ~$0.25 per million reads
- **Secrets Manager**: $0.40 per secret per month

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Submit a pull request

## License

MIT License - see LICENSE file for details

## Support

- **Documentation**: See `/docs` folder for detailed guides
- **Issues**: Report bugs via GitHub Issues
- **Security**: Report vulnerabilities to security@example.com

## Acknowledgments

- Based on Azure APIM policies architecture
- Implements MCP specification by Anthropic
- Compatible with GitHub Copilot's MCP client