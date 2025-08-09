#!/bin/bash

# GitHub Copilot MCP Integration Test Script
# Tests compatibility with GitHub Copilot's MCP client implementation

set -e

# Configuration
API_GATEWAY_URL="${API_GATEWAY_URL:-https://your-api-gateway-url.execute-api.us-east-1.amazonaws.com/v1}"
GITHUB_CLIENT_ID="${GITHUB_CLIENT_ID:-github-copilot}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Helper functions
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

log_test() {
    echo -e "${YELLOW}[TEST]${NC} $1"
}

log_config() {
    echo -e "${BLUE}[CONFIG]${NC} $1"
}

# Generate GitHub Copilot configuration
generate_copilot_config() {
    log_test "Generating GitHub Copilot MCP configuration..."
    
    CONFIG_FILE="github-copilot-mcp-config.json"
    
    cat > "$CONFIG_FILE" <<EOF
{
  "mcp_servers": [
    {
      "name": "hello-world-mcp",
      "url": "${API_GATEWAY_URL}/mcp",
      "auth": {
        "type": "oauth2",
        "authorization_url": "${API_GATEWAY_URL}/authorize",
        "token_url": "${API_GATEWAY_URL}/token",
        "client_id": "${GITHUB_CLIENT_ID}",
        "scopes": ["openid", "profile", "email"],
        "pkce": {
          "required": true,
          "code_challenge_method": "S256"
        }
      },
      "metadata_url": "${API_GATEWAY_URL}/mcp/meta",
      "capabilities": {
        "tools": true,
        "prompts": true,
        "resources": true
      }
    }
  ],
  "oauth_metadata": {
    "issuer": "${API_GATEWAY_URL}",
    "authorization_endpoint": "${API_GATEWAY_URL}/authorize",
    "token_endpoint": "${API_GATEWAY_URL}/token",
    "registration_endpoint": "${API_GATEWAY_URL}/register",
    "code_challenge_methods_supported": ["S256", "plain"],
    "response_types_supported": ["code"],
    "grant_types_supported": ["authorization_code", "refresh_token"]
  }
}
EOF
    
    log_info "✓ Configuration saved to $CONFIG_FILE"
    log_config "GitHub Copilot configuration:"
    cat "$CONFIG_FILE" | jq '.'
}

# Test 1: Register GitHub Copilot as client
test_register_copilot_client() {
    log_test "Registering GitHub Copilot as OAuth client..."
    
    registration_data=$(cat <<EOF
{
    "client_name": "GitHub Copilot",
    "redirect_uris": [
        "vscode://github.copilot-mcp/callback",
        "http://localhost:54321/callback",
        "https://copilot.github.com/callback"
    ],
    "client_uri": "https://github.com/features/copilot",
    "logo_uri": "https://github.githubassets.com/images/modules/logos_page/GitHub-Mark.png",
    "contacts": ["copilot-support@github.com"],
    "software_id": "github-copilot-mcp",
    "software_version": "1.0.0",
    "token_endpoint_auth_method": "none"
}
EOF
)
    
    response=$(curl -s -X POST "${API_GATEWAY_URL}/register" \
        -H "Content-Type: application/json" \
        -d "$registration_data")
    
    if echo "$response" | jq -e '.client_id' > /dev/null; then
        COPILOT_CLIENT_ID=$(echo "$response" | jq -r '.client_id')
        log_info "✓ GitHub Copilot client registered"
        log_info "  Client ID: $COPILOT_CLIENT_ID"
        echo "$response" | jq '.'
        export COPILOT_CLIENT_ID
    else
        log_error "✗ GitHub Copilot client registration failed"
        echo "$response"
        return 1
    fi
}

# Test 2: Verify MCP server metadata for Copilot
test_mcp_metadata_for_copilot() {
    log_test "Verifying MCP server metadata for GitHub Copilot..."
    
    response=$(curl -s -X GET "${API_GATEWAY_URL}/mcp/meta")
    
    # Check required fields for Copilot
    if echo "$response" | jq -e '.mcp_version' > /dev/null && \
       echo "$response" | jq -e '.authorization_servers[]' > /dev/null; then
        log_info "✓ MCP metadata contains required fields for Copilot"
        
        # Verify MCP version
        mcp_version=$(echo "$response" | jq -r '.mcp_version')
        if [ "$mcp_version" = "2024-11-05" ]; then
            log_info "✓ MCP version is compatible: $mcp_version"
        else
            log_error "⚠ MCP version may not be compatible: $mcp_version"
        fi
        
        echo "$response" | jq '.'
    else
        log_error "✗ MCP metadata missing required fields for Copilot"
        echo "$response"
        return 1
    fi
}

# Test 3: Simulate Copilot authorization flow
test_copilot_auth_flow() {
    log_test "Simulating GitHub Copilot authorization flow..."
    
    # Generate PKCE parameters as Copilot would
    CODE_VERIFIER=$(openssl rand -base64 96 | tr -d "=+/" | cut -c1-128)
    CODE_CHALLENGE=$(echo -n "$CODE_VERIFIER" | openssl dgst -sha256 -binary | base64 | tr -d "=" | tr '+/' '-_')
    STATE=$(openssl rand -base64 32 | tr -d "=+/")
    
    log_info "PKCE parameters:"
    log_info "  Code Verifier length: ${#CODE_VERIFIER}"
    log_info "  Code Challenge: $CODE_CHALLENGE"
    
    # Build authorization URL with resource parameter (MCP-specific)
    AUTH_URL="${API_GATEWAY_URL}/authorize?"
    AUTH_URL="${AUTH_URL}response_type=code&"
    AUTH_URL="${AUTH_URL}client_id=${COPILOT_CLIENT_ID}&"
    AUTH_URL="${AUTH_URL}redirect_uri=vscode://github.copilot-mcp/callback&"
    AUTH_URL="${AUTH_URL}scope=openid%20profile%20email&"
    AUTH_URL="${AUTH_URL}state=${STATE}&"
    AUTH_URL="${AUTH_URL}code_challenge=${CODE_CHALLENGE}&"
    AUTH_URL="${AUTH_URL}code_challenge_method=S256&"
    AUTH_URL="${AUTH_URL}resource=${API_GATEWAY_URL}/mcp"  # MCP resource parameter
    
    log_info "Authorization URL for Copilot:"
    echo "$AUTH_URL"
    
    # Test the authorization endpoint
    response=$(curl -s -I -X GET "$AUTH_URL")
    
    if echo "$response" | grep -q "302"; then
        log_info "✓ Authorization endpoint accepts Copilot request"
        location=$(echo "$response" | grep -i "location:" | cut -d' ' -f2 | tr -d '\r')
        log_info "  Redirect location: ${location:0:100}..."
    else
        log_error "✗ Authorization endpoint rejected Copilot request"
        echo "$response"
        return 1
    fi
}

# Test 4: Test WWW-Authenticate header
test_www_authenticate_header() {
    log_test "Testing WWW-Authenticate header for unauthorized requests..."
    
    response=$(curl -s -I -X POST "${API_GATEWAY_URL}/mcp" \
        -H "Content-Type: application/json" \
        -d '{"jsonrpc":"2.0","id":1,"method":"ping","params":{}}')
    
    if echo "$response" | grep -qi "www-authenticate:"; then
        www_auth=$(echo "$response" | grep -i "www-authenticate:" | cut -d' ' -f2-)
        log_info "✓ WWW-Authenticate header present"
        log_info "  Header value: $www_auth"
        
        # Check if it contains Bearer realm
        if echo "$www_auth" | grep -q "Bearer"; then
            log_info "✓ WWW-Authenticate uses Bearer scheme"
        else
            log_error "⚠ WWW-Authenticate doesn't use Bearer scheme"
        fi
    else
        log_error "✗ WWW-Authenticate header missing"
        echo "$response"
        return 1
    fi
}

# Test 5: Validate discovery endpoints
test_discovery_endpoints() {
    log_test "Validating discovery endpoints for Copilot..."
    
    # Test OAuth discovery
    oauth_response=$(curl -s -X GET "${API_GATEWAY_URL}/.well-known/oauth-authorization-server")
    
    # Check for required PKCE support
    if echo "$oauth_response" | jq -e '.code_challenge_methods_supported | contains(["S256"])' > /dev/null; then
        log_info "✓ S256 code challenge method supported"
    else
        log_error "✗ S256 code challenge method not supported"
        return 1
    fi
    
    # Check for authorization code grant
    if echo "$oauth_response" | jq -e '.grant_types_supported | contains(["authorization_code"])' > /dev/null; then
        log_info "✓ Authorization code grant supported"
    else
        log_error "✗ Authorization code grant not supported"
        return 1
    fi
    
    # Test OpenID discovery
    openid_response=$(curl -s -X GET "${API_GATEWAY_URL}/.well-known/openid-configuration")
    
    if echo "$openid_response" | jq -e '.issuer' > /dev/null; then
        log_info "✓ OpenID configuration available"
        issuer=$(echo "$openid_response" | jq -r '.issuer')
        log_info "  Issuer: $issuer"
    else
        log_error "✗ OpenID configuration invalid"
        return 1
    fi
}

# Test 6: Generate VSCode extension configuration
generate_vscode_config() {
    log_test "Generating VSCode extension configuration for Copilot..."
    
    VSCODE_CONFIG_FILE="vscode-mcp-settings.json"
    
    cat > "$VSCODE_CONFIG_FILE" <<EOF
{
  "github.copilot.mcp.servers": [
    {
      "id": "hello-world-mcp",
      "name": "Hello World MCP Server",
      "endpoint": "${API_GATEWAY_URL}/mcp",
      "authentication": {
        "type": "oauth2",
        "flow": "authorization_code",
        "authorizationUrl": "${API_GATEWAY_URL}/authorize",
        "tokenUrl": "${API_GATEWAY_URL}/token",
        "clientId": "${COPILOT_CLIENT_ID}",
        "scopes": ["openid", "profile", "email"],
        "pkce": true,
        "codeChallengeMethod": "S256"
      },
      "metadata": {
        "url": "${API_GATEWAY_URL}/mcp/meta",
        "refreshInterval": 3600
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
          "enabled": true,
          "allowedSchemes": ["file", "https"]
        }
      }
    }
  ],
  "github.copilot.mcp.enabled": true,
  "github.copilot.mcp.debug": true
}
EOF
    
    log_info "✓ VSCode configuration saved to $VSCODE_CONFIG_FILE"
    log_config "VSCode MCP settings:"
    cat "$VSCODE_CONFIG_FILE" | jq '.'
}

# Test 7: Test MCP operations that Copilot would use
test_copilot_mcp_operations() {
    log_test "Testing MCP operations commonly used by Copilot..."
    
    # This requires a valid token - in real scenario, Copilot would obtain this
    read -p "Enter a valid access token (or press Enter to skip): " ACCESS_TOKEN
    
    if [ -z "$ACCESS_TOKEN" ]; then
        log_info "Skipping Copilot MCP operations test (no access token provided)"
        return 0
    fi
    
    # Test initialize (first call Copilot makes)
    log_test "Testing MCP initialize..."
    response=$(curl -s -X POST "${API_GATEWAY_URL}/mcp" \
        -H "Content-Type: application/json" \
        -H "Authorization: Bearer $ACCESS_TOKEN" \
        -d '{
            "jsonrpc": "2.0",
            "id": "copilot-1",
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {
                    "tools": {},
                    "prompts": {},
                    "resources": {}
                },
                "clientInfo": {
                    "name": "GitHub Copilot",
                    "version": "1.0.0"
                }
            }
        }')
    
    if echo "$response" | jq -e '.result.serverInfo' > /dev/null; then
        log_info "✓ MCP initialize successful"
        server_name=$(echo "$response" | jq -r '.result.serverInfo.name')
        log_info "  Server: $server_name"
    else
        log_error "✗ MCP initialize failed"
        echo "$response"
        return 1
    fi
    
    # Test tools list (Copilot discovers available tools)
    log_test "Testing MCP tools list..."
    response=$(curl -s -X POST "${API_GATEWAY_URL}/mcp" \
        -H "Content-Type: application/json" \
        -H "Authorization: Bearer $ACCESS_TOKEN" \
        -d '{
            "jsonrpc": "2.0",
            "id": "copilot-2",
            "method": "tools/list",
            "params": {}
        }')
    
    if echo "$response" | jq -e '.result.tools[]' > /dev/null; then
        tool_count=$(echo "$response" | jq '.result.tools | length')
        log_info "✓ MCP tools list successful"
        log_info "  Available tools: $tool_count"
        echo "$response" | jq '.result.tools[].name'
    else
        log_error "✗ MCP tools list failed"
        echo "$response"
    fi
}

# Main test execution
main() {
    echo "========================================="
    echo "GitHub Copilot MCP Integration Test"
    echo "========================================="
    echo
    log_info "API Gateway URL: $API_GATEWAY_URL"
    echo
    
    # Run tests
    generate_copilot_config
    echo
    test_register_copilot_client
    echo
    test_mcp_metadata_for_copilot
    echo
    test_copilot_auth_flow
    echo
    test_www_authenticate_header
    echo
    test_discovery_endpoints
    echo
    generate_vscode_config
    echo
    test_copilot_mcp_operations
    
    echo
    echo "========================================="
    log_info "GitHub Copilot integration test completed!"
    log_config "To use with GitHub Copilot:"
    log_config "1. Copy the generated configurations to your VSCode settings"
    log_config "2. Ensure the MCP server is deployed and accessible"
    log_config "3. Register your Copilot instance using the client ID: $COPILOT_CLIENT_ID"
    echo "========================================="
}

# Check dependencies
check_dependencies() {
    for cmd in curl jq openssl; do
        if ! command -v $cmd &> /dev/null; then
            log_error "$cmd is required but not installed"
            exit 1
        fi
    done
}

check_dependencies
main