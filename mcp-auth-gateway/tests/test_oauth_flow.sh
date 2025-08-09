#!/bin/bash

# MCP OAuth Flow Test Script
# Tests the complete OAuth 2.0 authorization code flow with PKCE

set -e

# Configuration
API_GATEWAY_URL="${API_GATEWAY_URL:-https://your-api-gateway-url.execute-api.us-east-1.amazonaws.com/v1}"
CLIENT_NAME="${CLIENT_NAME:-MCP Test Client}"
REDIRECT_URI="${REDIRECT_URI:-http://localhost:8080/callback}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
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

# Generate PKCE parameters
generate_pkce() {
    # Generate code verifier (43-128 characters)
    CODE_VERIFIER=$(openssl rand -base64 32 | tr -d "=+/" | cut -c1-43)
    
    # Generate code challenge using S256 method
    CODE_CHALLENGE=$(echo -n "$CODE_VERIFIER" | openssl dgst -sha256 -binary | base64 | tr -d "=+" | tr '/' '_')
    
    log_info "Generated PKCE parameters:"
    log_info "  Code Verifier: $CODE_VERIFIER"
    log_info "  Code Challenge: $CODE_CHALLENGE"
}

# Test 1: Metadata Discovery
test_metadata_discovery() {
    log_test "Testing OAuth metadata discovery..."
    
    # Test OAuth authorization server metadata
    response=$(curl -s -X GET "${API_GATEWAY_URL}/.well-known/oauth-authorization-server")
    
    if echo "$response" | jq -e '.issuer' > /dev/null; then
        log_info "✓ OAuth metadata endpoint working"
        echo "$response" | jq '.'
    else
        log_error "✗ OAuth metadata endpoint failed"
        echo "$response"
        return 1
    fi
    
    # Test OpenID configuration
    log_test "Testing OpenID configuration discovery..."
    response=$(curl -s -X GET "${API_GATEWAY_URL}/.well-known/openid-configuration")
    
    if echo "$response" | jq -e '.issuer' > /dev/null; then
        log_info "✓ OpenID configuration endpoint working"
        echo "$response" | jq '.'
    else
        log_error "✗ OpenID configuration endpoint failed"
        echo "$response"
        return 1
    fi
}

# Test 2: Dynamic Client Registration
test_client_registration() {
    log_test "Testing dynamic client registration..."
    
    registration_data=$(cat <<EOF
{
    "client_name": "$CLIENT_NAME",
    "redirect_uris": ["$REDIRECT_URI"],
    "client_uri": "https://example.com",
    "token_endpoint_auth_method": "none"
}
EOF
)
    
    response=$(curl -s -X POST "${API_GATEWAY_URL}/register" \
        -H "Content-Type: application/json" \
        -d "$registration_data")
    
    if echo "$response" | jq -e '.client_id' > /dev/null; then
        CLIENT_ID=$(echo "$response" | jq -r '.client_id')
        log_info "✓ Client registration successful"
        log_info "  Client ID: $CLIENT_ID"
        echo "$response" | jq '.'
        export CLIENT_ID
    else
        log_error "✗ Client registration failed"
        echo "$response"
        return 1
    fi
}

# Test 3: Authorization Request
test_authorization_request() {
    log_test "Testing authorization request with PKCE..."
    
    generate_pkce
    
    # Generate state parameter
    STATE=$(openssl rand -base64 16 | tr -d "=+/")
    
    # Build authorization URL
    AUTH_URL="${API_GATEWAY_URL}/authorize?"
    AUTH_URL="${AUTH_URL}response_type=code&"
    AUTH_URL="${AUTH_URL}client_id=${CLIENT_ID}&"
    AUTH_URL="${AUTH_URL}redirect_uri=${REDIRECT_URI}&"
    AUTH_URL="${AUTH_URL}scope=openid%20profile%20email&"
    AUTH_URL="${AUTH_URL}state=${STATE}&"
    AUTH_URL="${AUTH_URL}code_challenge=${CODE_CHALLENGE}&"
    AUTH_URL="${AUTH_URL}code_challenge_method=S256"
    
    log_info "Authorization URL:"
    echo "$AUTH_URL"
    
    # Test the authorization endpoint (should redirect)
    response=$(curl -s -I -X GET "$AUTH_URL")
    
    if echo "$response" | grep -q "302"; then
        log_info "✓ Authorization endpoint returned redirect"
        echo "$response" | head -n 5
    else
        log_error "✗ Authorization endpoint did not redirect"
        echo "$response"
        return 1
    fi
}

# Test 4: Token Exchange (requires manual authorization code)
test_token_exchange() {
    log_test "Testing token exchange..."
    
    # This would normally come from the redirect after user authorization
    read -p "Enter authorization code from redirect (or press Enter to skip): " AUTH_CODE
    
    if [ -z "$AUTH_CODE" ]; then
        log_info "Skipping token exchange test (no authorization code provided)"
        return 0
    fi
    
    # Exchange authorization code for tokens
    token_data="grant_type=authorization_code&"
    token_data="${token_data}code=${AUTH_CODE}&"
    token_data="${token_data}redirect_uri=${REDIRECT_URI}&"
    token_data="${token_data}client_id=${CLIENT_ID}&"
    token_data="${token_data}code_verifier=${CODE_VERIFIER}"
    
    response=$(curl -s -X POST "${API_GATEWAY_URL}/token" \
        -H "Content-Type: application/x-www-form-urlencoded" \
        -d "$token_data")
    
    if echo "$response" | jq -e '.access_token' > /dev/null; then
        ACCESS_TOKEN=$(echo "$response" | jq -r '.access_token')
        REFRESH_TOKEN=$(echo "$response" | jq -r '.refresh_token')
        log_info "✓ Token exchange successful"
        log_info "  Access Token: ${ACCESS_TOKEN:0:50}..."
        echo "$response" | jq '.'
        export ACCESS_TOKEN
        export REFRESH_TOKEN
    else
        log_error "✗ Token exchange failed"
        echo "$response"
        return 1
    fi
}

# Test 5: Refresh Token
test_refresh_token() {
    log_test "Testing refresh token..."
    
    if [ -z "$REFRESH_TOKEN" ]; then
        log_info "Skipping refresh token test (no refresh token available)"
        return 0
    fi
    
    refresh_data="grant_type=refresh_token&"
    refresh_data="${refresh_data}refresh_token=${REFRESH_TOKEN}&"
    refresh_data="${refresh_data}client_id=${CLIENT_ID}"
    
    response=$(curl -s -X POST "${API_GATEWAY_URL}/token" \
        -H "Content-Type: application/x-www-form-urlencoded" \
        -d "$refresh_data")
    
    if echo "$response" | jq -e '.access_token' > /dev/null; then
        NEW_ACCESS_TOKEN=$(echo "$response" | jq -r '.access_token')
        log_info "✓ Token refresh successful"
        log_info "  New Access Token: ${NEW_ACCESS_TOKEN:0:50}..."
        echo "$response" | jq '.'
        export ACCESS_TOKEN=$NEW_ACCESS_TOKEN
    else
        log_error "✗ Token refresh failed"
        echo "$response"
        return 1
    fi
}

# Test 6: MCP Server Metadata
test_mcp_metadata() {
    log_test "Testing MCP server metadata..."
    
    response=$(curl -s -X GET "${API_GATEWAY_URL}/mcp/meta")
    
    if echo "$response" | jq -e '.mcp_version' > /dev/null; then
        log_info "✓ MCP metadata endpoint working"
        echo "$response" | jq '.'
    else
        log_error "✗ MCP metadata endpoint failed"
        echo "$response"
        return 1
    fi
}

# Test 7: Protected MCP Server Access
test_mcp_server_protected() {
    log_test "Testing protected MCP server access without token..."
    
    # Test without token (should fail)
    response=$(curl -s -w "\n%{http_code}" -X POST "${API_GATEWAY_URL}/mcp" \
        -H "Content-Type: application/json" \
        -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{}}}')
    
    http_code=$(echo "$response" | tail -n 1)
    body=$(echo "$response" | head -n -1)
    
    if [ "$http_code" = "401" ]; then
        log_info "✓ MCP server correctly rejected unauthorized request"
    else
        log_error "✗ MCP server did not reject unauthorized request (HTTP $http_code)"
        echo "$body"
    fi
    
    # Test with token (if available)
    if [ ! -z "$ACCESS_TOKEN" ]; then
        log_test "Testing protected MCP server access with token..."
        
        response=$(curl -s -w "\n%{http_code}" -X POST "${API_GATEWAY_URL}/mcp" \
            -H "Content-Type: application/json" \
            -H "Authorization: Bearer $ACCESS_TOKEN" \
            -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{}}}')
        
        http_code=$(echo "$response" | tail -n 1)
        body=$(echo "$response" | head -n -1)
        
        if [ "$http_code" = "200" ]; then
            log_info "✓ MCP server accepted authorized request"
            echo "$body" | jq '.'
        else
            log_error "✗ MCP server rejected authorized request (HTTP $http_code)"
            echo "$body"
        fi
    else
        log_info "Skipping authorized MCP server test (no access token available)"
    fi
}

# Test 8: MCP Protocol Operations
test_mcp_operations() {
    if [ -z "$ACCESS_TOKEN" ]; then
        log_info "Skipping MCP operations test (no access token available)"
        return 0
    fi
    
    log_test "Testing MCP tools list..."
    response=$(curl -s -X POST "${API_GATEWAY_URL}/mcp" \
        -H "Content-Type: application/json" \
        -H "Authorization: Bearer $ACCESS_TOKEN" \
        -d '{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}')
    
    if echo "$response" | jq -e '.result.tools' > /dev/null; then
        log_info "✓ MCP tools list successful"
        echo "$response" | jq '.'
    else
        log_error "✗ MCP tools list failed"
        echo "$response"
    fi
    
    log_test "Testing MCP tool call..."
    response=$(curl -s -X POST "${API_GATEWAY_URL}/mcp" \
        -H "Content-Type: application/json" \
        -H "Authorization: Bearer $ACCESS_TOKEN" \
        -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"hello","arguments":{"name":"Test User"}}}')
    
    if echo "$response" | jq -e '.result.content' > /dev/null; then
        log_info "✓ MCP tool call successful"
        echo "$response" | jq '.'
    else
        log_error "✗ MCP tool call failed"
        echo "$response"
    fi
}

# Main test execution
main() {
    echo "========================================="
    echo "MCP OAuth/OIDC Authentication Gateway Test"
    echo "========================================="
    echo
    log_info "API Gateway URL: $API_GATEWAY_URL"
    echo
    
    # Run tests
    test_metadata_discovery
    echo
    test_client_registration
    echo
    test_authorization_request
    echo
    test_token_exchange
    echo
    test_refresh_token
    echo
    test_mcp_metadata
    echo
    test_mcp_server_protected
    echo
    test_mcp_operations
    
    echo
    echo "========================================="
    log_info "Test suite completed!"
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