#!/bin/bash

# OAuth 2.0 On-Behalf-Of (OBO) Flow Test Script
# Tests the complete OBO flow for MCP servers accessing downstream APIs

set -e

# Configuration
API_GATEWAY_URL="${API_GATEWAY_URL:-https://your-api-gateway-url.execute-api.us-east-1.amazonaws.com/v1}"
AUTH_SERVER="${AUTH_SERVER:-https://login.microsoftonline.com}"
TENANT_ID="${TENANT_ID:-your-tenant-id}"
CLIENT_APP_ID="${CLIENT_APP_ID:-your-client-app-id}"
CLIENT_APP_SECRET="${CLIENT_APP_SECRET:-your-client-app-secret}"
MCP_SERVER_CLIENT_ID="${MCP_SERVER_CLIENT_ID:-mcp-server-client-id}"
MCP_SERVER_SECRET="${MCP_SERVER_SECRET:-mcp-server-secret}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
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

log_step() {
    echo -e "${BLUE}[STEP]${NC} $1"
}

log_result() {
    echo -e "${CYAN}[RESULT]${NC} $1"
}

# Test 1: Get Initial User Token
test_get_user_token() {
    log_test "Getting initial user token..."
    
    # This would typically be done through the authorization code flow
    # For testing, we'll use client credentials or a pre-obtained token
    
    if [ -n "$USER_ACCESS_TOKEN" ]; then
        log_info "Using provided user access token"
        return 0
    fi
    
    # Simulate getting user token (in reality, this would be from auth code flow)
    log_step "Simulating user authentication..."
    
    # Generate PKCE parameters
    CODE_VERIFIER=$(openssl rand -base64 32 | tr -d "=+/" | cut -c1-43)
    CODE_CHALLENGE=$(echo -n "$CODE_VERIFIER" | openssl dgst -sha256 -binary | base64 | tr -d "=" | tr '+/' '-_')
    
    AUTH_URL="${AUTH_SERVER}/${TENANT_ID}/oauth2/v2.0/authorize"
    AUTH_PARAMS="response_type=code"
    AUTH_PARAMS="${AUTH_PARAMS}&client_id=${CLIENT_APP_ID}"
    AUTH_PARAMS="${AUTH_PARAMS}&redirect_uri=${API_GATEWAY_URL}/oauth/callback"
    AUTH_PARAMS="${AUTH_PARAMS}&scope=openid%20profile%20email%20https://mcp-server.example.com/.default"
    AUTH_PARAMS="${AUTH_PARAMS}&code_challenge=${CODE_CHALLENGE}"
    AUTH_PARAMS="${AUTH_PARAMS}&code_challenge_method=S256"
    
    log_info "Authorization URL:"
    echo "${AUTH_URL}?${AUTH_PARAMS}"
    echo
    
    read -p "Please authenticate and enter the authorization code: " AUTH_CODE
    
    if [ -z "$AUTH_CODE" ]; then
        log_error "No authorization code provided"
        return 1
    fi
    
    # Exchange code for token
    log_step "Exchanging authorization code for token..."
    
    TOKEN_RESPONSE=$(curl -s -X POST "${AUTH_SERVER}/${TENANT_ID}/oauth2/v2.0/token" \
        -H "Content-Type: application/x-www-form-urlencoded" \
        -d "grant_type=authorization_code" \
        -d "code=${AUTH_CODE}" \
        -d "client_id=${CLIENT_APP_ID}" \
        -d "client_secret=${CLIENT_APP_SECRET}" \
        -d "redirect_uri=${API_GATEWAY_URL}/oauth/callback" \
        -d "code_verifier=${CODE_VERIFIER}")
    
    USER_ACCESS_TOKEN=$(echo "$TOKEN_RESPONSE" | jq -r '.access_token')
    
    if [ "$USER_ACCESS_TOKEN" = "null" ] || [ -z "$USER_ACCESS_TOKEN" ]; then
        log_error "Failed to get user access token"
        echo "$TOKEN_RESPONSE" | jq '.'
        return 1
    fi
    
    log_info "✓ User access token obtained"
    export USER_ACCESS_TOKEN
}

# Test 2: Call MCP Server (triggers OBO internally)
test_mcp_server_with_obo() {
    log_test "Calling MCP server with OBO-enabled tools..."
    
    if [ -z "$USER_ACCESS_TOKEN" ]; then
        log_error "No user access token available"
        return 1
    fi
    
    # Initialize MCP session
    log_step "Initializing MCP session..."
    
    INIT_RESPONSE=$(curl -s -X POST "${API_GATEWAY_URL}/mcp" \
        -H "Authorization: Bearer $USER_ACCESS_TOKEN" \
        -H "Content-Type: application/json" \
        -d '{
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {
                    "name": "OBO Test Client",
                    "version": "1.0.0"
                }
            }
        }')
    
    if echo "$INIT_RESPONSE" | jq -e '.result.serverInfo' > /dev/null; then
        log_info "✓ MCP session initialized"
        SERVER_NAME=$(echo "$INIT_RESPONSE" | jq -r '.result.serverInfo.name')
        log_result "Server: $SERVER_NAME"
        
        # Check for OBO support
        if echo "$INIT_RESPONSE" | jq -e '.result.capabilities.extensions.obo.enabled' > /dev/null; then
            log_info "✓ Server supports OBO flow"
            DOWNSTREAM_RESOURCES=$(echo "$INIT_RESPONSE" | jq -r '.result.capabilities.extensions.obo.downstream_resources[]')
            log_result "Downstream resources: $DOWNSTREAM_RESOURCES"
        fi
    else
        log_error "✗ MCP initialization failed"
        echo "$INIT_RESPONSE" | jq '.'
        return 1
    fi
    
    # List available tools
    log_step "Listing available OBO tools..."
    
    TOOLS_RESPONSE=$(curl -s -X POST "${API_GATEWAY_URL}/mcp" \
        -H "Authorization: Bearer $USER_ACCESS_TOKEN" \
        -H "Content-Type: application/json" \
        -d '{
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/list",
            "params": {}
        }')
    
    if echo "$TOOLS_RESPONSE" | jq -e '.result.tools' > /dev/null; then
        log_info "✓ Tools list retrieved"
        echo "$TOOLS_RESPONSE" | jq '.result.tools[].name'
    else
        log_error "✗ Failed to get tools list"
        echo "$TOOLS_RESPONSE" | jq '.'
    fi
    
    # Call OBO-enabled tool (get user profile)
    log_step "Calling OBO tool: get_user_profile..."
    
    PROFILE_RESPONSE=$(curl -s -X POST "${API_GATEWAY_URL}/mcp" \
        -H "Authorization: Bearer $USER_ACCESS_TOKEN" \
        -H "Content-Type: application/json" \
        -d '{
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "get_user_profile",
                "arguments": {
                    "include_photo": false
                }
            }
        }')
    
    if echo "$PROFILE_RESPONSE" | jq -e '.result.content' > /dev/null; then
        log_info "✓ User profile retrieved via OBO"
        echo "$PROFILE_RESPONSE" | jq '.result.content[].text'
    else
        log_error "✗ Failed to get user profile"
        echo "$PROFILE_RESPONSE" | jq '.'
    fi
}

# Test 3: Direct OBO Token Exchange
test_direct_obo_exchange() {
    log_test "Testing direct OBO token exchange..."
    
    if [ -z "$USER_ACCESS_TOKEN" ]; then
        log_error "No user access token available"
        return 1
    fi
    
    log_step "Exchanging user token for Graph API token via OBO..."
    
    OBO_RESPONSE=$(curl -s -X POST "${API_GATEWAY_URL}/oauth/token/obo" \
        -H "Content-Type: application/x-www-form-urlencoded" \
        -d "grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer" \
        -d "client_id=${MCP_SERVER_CLIENT_ID}" \
        -d "client_secret=${MCP_SERVER_SECRET}" \
        -d "assertion=${USER_ACCESS_TOKEN}" \
        -d "scope=https://graph.microsoft.com/User.Read" \
        -d "requested_token_use=on_behalf_of")
    
    OBO_TOKEN=$(echo "$OBO_RESPONSE" | jq -r '.access_token')
    
    if [ "$OBO_TOKEN" = "null" ] || [ -z "$OBO_TOKEN" ]; then
        log_error "✗ OBO token exchange failed"
        echo "$OBO_RESPONSE" | jq '.'
        return 1
    fi
    
    log_info "✓ OBO token obtained"
    export OBO_TOKEN
    
    # Decode token to check claims
    log_step "Analyzing OBO token claims..."
    
    # Extract and decode the payload (middle part of JWT)
    TOKEN_PAYLOAD=$(echo "$OBO_TOKEN" | cut -d. -f2)
    # Add padding if needed
    case $((${#TOKEN_PAYLOAD} % 4)) in
        2) TOKEN_PAYLOAD="${TOKEN_PAYLOAD}==" ;;
        3) TOKEN_PAYLOAD="${TOKEN_PAYLOAD}=" ;;
    esac
    
    DECODED_CLAIMS=$(echo "$TOKEN_PAYLOAD" | base64 -d 2>/dev/null | jq '.' 2>/dev/null || echo "{}")
    
    if [ "$DECODED_CLAIMS" != "{}" ]; then
        log_result "Token claims:"
        echo "$DECODED_CLAIMS" | jq '{sub, aud, scp, azp}'
    fi
}

# Test 4: Use OBO Token with Downstream API
test_downstream_api_access() {
    log_test "Testing downstream API access with OBO token..."
    
    if [ -z "$OBO_TOKEN" ]; then
        log_warning "No OBO token available, skipping downstream API test"
        return 0
    fi
    
    log_step "Calling Microsoft Graph API with OBO token..."
    
    GRAPH_RESPONSE=$(curl -s -X GET "https://graph.microsoft.com/v1.0/me" \
        -H "Authorization: Bearer $OBO_TOKEN")
    
    if echo "$GRAPH_RESPONSE" | jq -e '.displayName' > /dev/null; then
        log_info "✓ Successfully accessed Graph API with OBO token"
        log_result "User: $(echo "$GRAPH_RESPONSE" | jq -r '.displayName')"
        log_result "Email: $(echo "$GRAPH_RESPONSE" | jq -r '.mail // .userPrincipalName')"
    else
        log_error "✗ Failed to access Graph API"
        echo "$GRAPH_RESPONSE" | jq '.'
    fi
}

# Test 5: Test Delegation Chain Depth
test_delegation_chain_depth() {
    log_test "Testing delegation chain depth limits..."
    
    if [ -z "$USER_ACCESS_TOKEN" ]; then
        log_warning "No user access token available, skipping delegation depth test"
        return 0
    fi
    
    log_step "Attempting to create excessive delegation chain..."
    
    # This would attempt to create a chain that exceeds the maximum depth
    # In practice, this would involve multiple OBO exchanges
    
    log_info "Maximum delegation depth: ${MAX_DELEGATION_DEPTH:-3}"
    
    # Simulate multiple delegations
    CURRENT_TOKEN="$USER_ACCESS_TOKEN"
    
    for i in {1..4}; do
        log_step "Delegation level $i..."
        
        DELEGATION_RESPONSE=$(curl -s -X POST "${API_GATEWAY_URL}/oauth/token/obo" \
            -H "Content-Type: application/x-www-form-urlencoded" \
            -d "grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer" \
            -d "client_id=${MCP_SERVER_CLIENT_ID}" \
            -d "client_secret=${MCP_SERVER_SECRET}" \
            -d "assertion=${CURRENT_TOKEN}" \
            -d "scope=https://graph.microsoft.com/User.Read" \
            -d "requested_token_use=on_behalf_of")
        
        if echo "$DELEGATION_RESPONSE" | jq -e '.access_token' > /dev/null; then
            log_info "✓ Delegation level $i succeeded"
            CURRENT_TOKEN=$(echo "$DELEGATION_RESPONSE" | jq -r '.access_token')
        else
            log_info "✓ Delegation blocked at level $i (expected behavior)"
            ERROR_MSG=$(echo "$DELEGATION_RESPONSE" | jq -r '.error_description')
            log_result "Error: $ERROR_MSG"
            break
        fi
    done
}

# Test 6: Test Token Caching
test_token_caching() {
    log_test "Testing OBO token caching..."
    
    if [ -z "$USER_ACCESS_TOKEN" ]; then
        log_warning "No user access token available, skipping caching test"
        return 0
    fi
    
    log_step "First OBO token request (should cache)..."
    
    START_TIME=$(date +%s%3N)
    
    OBO_RESPONSE_1=$(curl -s -X POST "${API_GATEWAY_URL}/oauth/token/obo" \
        -H "Content-Type: application/x-www-form-urlencoded" \
        -d "grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer" \
        -d "client_id=${MCP_SERVER_CLIENT_ID}" \
        -d "client_secret=${MCP_SERVER_SECRET}" \
        -d "assertion=${USER_ACCESS_TOKEN}" \
        -d "scope=https://graph.microsoft.com/User.Read" \
        -d "requested_token_use=on_behalf_of")
    
    END_TIME_1=$(date +%s%3N)
    DURATION_1=$((END_TIME_1 - START_TIME))
    
    OBO_TOKEN_1=$(echo "$OBO_RESPONSE_1" | jq -r '.access_token')
    
    if [ "$OBO_TOKEN_1" != "null" ]; then
        log_info "✓ First request succeeded (${DURATION_1}ms)"
    else
        log_error "✗ First request failed"
        return 1
    fi
    
    log_step "Second OBO token request (should use cache)..."
    
    START_TIME=$(date +%s%3N)
    
    OBO_RESPONSE_2=$(curl -s -X POST "${API_GATEWAY_URL}/oauth/token/obo" \
        -H "Content-Type: application/x-www-form-urlencoded" \
        -d "grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer" \
        -d "client_id=${MCP_SERVER_CLIENT_ID}" \
        -d "client_secret=${MCP_SERVER_SECRET}" \
        -d "assertion=${USER_ACCESS_TOKEN}" \
        -d "scope=https://graph.microsoft.com/User.Read" \
        -d "requested_token_use=on_behalf_of")
    
    END_TIME_2=$(date +%s%3N)
    DURATION_2=$((END_TIME_2 - START_TIME))
    
    OBO_TOKEN_2=$(echo "$OBO_RESPONSE_2" | jq -r '.access_token')
    
    if [ "$OBO_TOKEN_2" != "null" ]; then
        log_info "✓ Second request succeeded (${DURATION_2}ms)"
        
        if [ "$DURATION_2" -lt "$DURATION_1" ]; then
            log_info "✓ Second request was faster (likely cached)"
        fi
        
        if [ "$OBO_TOKEN_1" = "$OBO_TOKEN_2" ]; then
            log_info "✓ Same token returned (confirmed caching)"
        fi
    else
        log_error "✗ Second request failed"
    fi
}

# Test 7: Test Security Validations
test_security_validations() {
    log_test "Testing OBO security validations..."
    
    # Test 1: Invalid assertion token
    log_step "Testing with invalid assertion token..."
    
    INVALID_RESPONSE=$(curl -s -X POST "${API_GATEWAY_URL}/oauth/token/obo" \
        -H "Content-Type: application/x-www-form-urlencoded" \
        -d "grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer" \
        -d "client_id=${MCP_SERVER_CLIENT_ID}" \
        -d "client_secret=${MCP_SERVER_SECRET}" \
        -d "assertion=invalid.token.here" \
        -d "scope=https://graph.microsoft.com/User.Read" \
        -d "requested_token_use=on_behalf_of")
    
    if echo "$INVALID_RESPONSE" | jq -e '.error' > /dev/null; then
        log_info "✓ Invalid token correctly rejected"
        log_result "Error: $(echo "$INVALID_RESPONSE" | jq -r '.error')"
    else
        log_error "✗ Invalid token not rejected"
    fi
    
    # Test 2: Wrong client credentials
    log_step "Testing with wrong client credentials..."
    
    WRONG_CREDS_RESPONSE=$(curl -s -X POST "${API_GATEWAY_URL}/oauth/token/obo" \
        -H "Content-Type: application/x-www-form-urlencoded" \
        -d "grant_type=urn:ietf:params:oauth:grant-type:jwt-bearer" \
        -d "client_id=${MCP_SERVER_CLIENT_ID}" \
        -d "client_secret=wrong_secret" \
        -d "assertion=${USER_ACCESS_TOKEN}" \
        -d "scope=https://graph.microsoft.com/User.Read" \
        -d "requested_token_use=on_behalf_of")
    
    if echo "$WRONG_CREDS_RESPONSE" | jq -e '.error' > /dev/null; then
        log_info "✓ Wrong credentials correctly rejected"
        log_result "Error: $(echo "$WRONG_CREDS_RESPONSE" | jq -r '.error')"
    else
        log_error "✗ Wrong credentials not rejected"
    fi
    
    # Test 3: Wrong grant type
    log_step "Testing with wrong grant type..."
    
    WRONG_GRANT_RESPONSE=$(curl -s -X POST "${API_GATEWAY_URL}/oauth/token/obo" \
        -H "Content-Type: application/x-www-form-urlencoded" \
        -d "grant_type=client_credentials" \
        -d "client_id=${MCP_SERVER_CLIENT_ID}" \
        -d "client_secret=${MCP_SERVER_SECRET}" \
        -d "scope=https://graph.microsoft.com/User.Read")
    
    if echo "$WRONG_GRANT_RESPONSE" | jq -e '.error' > /dev/null; then
        log_info "✓ Wrong grant type correctly rejected"
        log_result "Error: $(echo "$WRONG_GRANT_RESPONSE" | jq -r '.error')"
    else
        log_error "✗ Wrong grant type not rejected"
    fi
}

# Main test execution
main() {
    echo "========================================="
    echo "OAuth 2.0 On-Behalf-Of (OBO) Flow Test"
    echo "========================================="
    echo
    log_info "API Gateway URL: $API_GATEWAY_URL"
    log_info "Tenant ID: $TENANT_ID"
    echo
    
    # Check if user token is provided
    if [ -n "$1" ]; then
        USER_ACCESS_TOKEN="$1"
        log_info "Using provided user access token"
    fi
    
    # Run tests
    test_get_user_token
    echo
    
    test_mcp_server_with_obo
    echo
    
    test_direct_obo_exchange
    echo
    
    test_downstream_api_access
    echo
    
    test_delegation_chain_depth
    echo
    
    test_token_caching
    echo
    
    test_security_validations
    echo
    
    echo "========================================="
    log_info "OBO flow test suite completed!"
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
main "$@"