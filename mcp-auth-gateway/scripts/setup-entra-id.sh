#!/bin/bash

# Microsoft Entra ID Automated Setup Script for MCP OAuth Gateway
# This script automates the creation and configuration of an Entra ID app registration

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration variables
APP_NAME="${APP_NAME:-MCP OAuth Gateway}"
APP_DESCRIPTION="${APP_DESCRIPTION:-OAuth 2.0 and OIDC authentication gateway for MCP servers on AWS}"
API_GATEWAY_URL="${API_GATEWAY_URL:-}"
ENABLE_MULTITENANT="${ENABLE_MULTITENANT:-false}"
ENABLE_ADMIN_CONSENT="${ENABLE_ADMIN_CONSENT:-true}"
SECRET_EXPIRY_MONTHS="${SECRET_EXPIRY_MONTHS:-24}"
OUTPUT_FILE="${OUTPUT_FILE:-entra-id-config.json}"

# Helper functions
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_step() {
    echo -e "${BLUE}[STEP]${NC} $1"
}

# Check prerequisites
check_prerequisites() {
    log_step "Checking prerequisites..."
    
    # Check if Azure CLI is installed
    if ! command -v az &> /dev/null; then
        log_error "Azure CLI is not installed. Please install it first:"
        echo "  https://docs.microsoft.com/en-us/cli/azure/install-azure-cli"
        exit 1
    fi
    
    # Check if jq is installed
    if ! command -v jq &> /dev/null; then
        log_error "jq is not installed. Please install it first:"
        echo "  macOS: brew install jq"
        echo "  Linux: apt-get install jq or yum install jq"
        exit 1
    fi
    
    log_info "Prerequisites checked successfully"
}

# Login to Azure
azure_login() {
    log_step "Checking Azure login status..."
    
    if ! az account show &> /dev/null; then
        log_info "Not logged in to Azure. Initiating login..."
        az login
    else
        CURRENT_USER=$(az account show --query user.name -o tsv)
        log_info "Already logged in as: $CURRENT_USER"
    fi
    
    # Get tenant ID
    TENANT_ID=$(az account show --query tenantId -o tsv)
    log_info "Using tenant ID: $TENANT_ID"
}

# Get or set API Gateway URL
get_api_gateway_url() {
    if [ -z "$API_GATEWAY_URL" ]; then
        read -p "Enter your AWS API Gateway URL (e.g., https://xxx.execute-api.region.amazonaws.com/v1): " API_GATEWAY_URL
        
        if [ -z "$API_GATEWAY_URL" ]; then
            log_error "API Gateway URL is required"
            exit 1
        fi
    fi
    
    log_info "Using API Gateway URL: $API_GATEWAY_URL"
}

# Create app registration
create_app_registration() {
    log_step "Creating app registration..."
    
    # Determine sign-in audience
    if [ "$ENABLE_MULTITENANT" = "true" ]; then
        SIGN_IN_AUDIENCE="AzureADMultipleOrgs"
    else
        SIGN_IN_AUDIENCE="AzureADMyOrg"
    fi
    
    # Create the application
    APP_JSON=$(az ad app create \
        --display-name "$APP_NAME" \
        --sign-in-audience "$SIGN_IN_AUDIENCE" \
        --enable-access-token-issuance false \
        --enable-id-token-issuance true \
        --web-redirect-uris \
            "${API_GATEWAY_URL}/oauth/callback" \
            "https://${API_GATEWAY_URL}/oauth/callback" \
            "http://localhost:8080/callback" \
        --web-home-page-url "$API_GATEWAY_URL" \
        --optional-claims "{
            \"idToken\": [
                {\"name\": \"email\", \"essential\": false},
                {\"name\": \"family_name\", \"essential\": false},
                {\"name\": \"given_name\", \"essential\": false},
                {\"name\": \"preferred_username\", \"essential\": false}
            ],
            \"accessToken\": [
                {\"name\": \"email\", \"essential\": false},
                {\"name\": \"upn\", \"essential\": false},
                {\"name\": \"groups\", \"essential\": false}
            ]
        }")
    
    APP_ID=$(echo "$APP_JSON" | jq -r '.appId')
    OBJECT_ID=$(echo "$APP_JSON" | jq -r '.id')
    
    log_info "Created application with ID: $APP_ID"
    log_info "Object ID: $OBJECT_ID"
}

# Configure API permissions
configure_api_permissions() {
    log_step "Configuring API permissions..."
    
    # Microsoft Graph API ID
    GRAPH_API_ID="00000003-0000-0000-c000-000000000000"
    
    # Add delegated permissions
    log_info "Adding Microsoft Graph delegated permissions..."
    
    # Define permissions
    declare -A DELEGATED_PERMISSIONS=(
        ["User.Read"]="e1fe6dd8-ba31-4d61-89e7-88639da4683d"
        ["openid"]="37f7f235-527c-4136-accd-4a02d197296e"
        ["profile"]="14dad69e-099b-42c9-810b-d002981feec1"
        ["email"]="64a6cdd6-aab1-4aaf-94b8-3cc8405e90d0"
        ["offline_access"]="7427e0e9-2fba-42fe-b0c0-848c9e6a8182"
        ["Group.Read.All"]="5f8c59db-677d-491f-a6b8-5f174b11ec1d"
    )
    
    # Build permission JSON
    PERMISSIONS_JSON='{"requiredResourceAccess": [{"resourceAppId": "'$GRAPH_API_ID'", "resourceAccess": ['
    
    FIRST=true
    for PERM_NAME in "${!DELEGATED_PERMISSIONS[@]}"; do
        PERM_ID="${DELEGATED_PERMISSIONS[$PERM_NAME]}"
        if [ "$FIRST" = true ]; then
            FIRST=false
        else
            PERMISSIONS_JSON+=","
        fi
        PERMISSIONS_JSON+='{"id": "'$PERM_ID'", "type": "Scope"}'
    done
    
    # Add application permissions (optional)
    PERMISSIONS_JSON+=',{"id": "df021288-bdef-4463-88db-98f22de89214", "type": "Role"}' # User.Read.All
    PERMISSIONS_JSON+=',{"id": "5b567255-7703-4780-807c-7be8301ae99b", "type": "Role"}' # Group.Read.All
    
    PERMISSIONS_JSON+=']}]}'
    
    # Update app with permissions
    az ad app update --id "$APP_ID" --required-resource-accesses "$PERMISSIONS_JSON"
    
    log_info "API permissions configured successfully"
}

# Create service principal
create_service_principal() {
    log_step "Creating service principal..."
    
    SP_JSON=$(az ad sp create --id "$APP_ID")
    SP_OBJECT_ID=$(echo "$SP_JSON" | jq -r '.id')
    
    log_info "Created service principal with Object ID: $SP_OBJECT_ID"
}

# Create client secret
create_client_secret() {
    log_step "Creating client secret..."
    
    # Calculate expiry date
    if [[ "$OSTYPE" == "darwin"* ]]; then
        # macOS
        END_DATE=$(date -v +${SECRET_EXPIRY_MONTHS}m '+%Y-%m-%d')
    else
        # Linux
        END_DATE=$(date -d "+${SECRET_EXPIRY_MONTHS} months" '+%Y-%m-%d')
    fi
    
    SECRET_JSON=$(az ad app credential reset \
        --id "$APP_ID" \
        --display-name "MCP OAuth Gateway Secret - CLI Generated" \
        --end-date "$END_DATE")
    
    CLIENT_SECRET=$(echo "$SECRET_JSON" | jq -r '.password')
    
    log_info "Client secret created (expires: $END_DATE)"
    log_warning "IMPORTANT: Save the client secret securely - it won't be shown again!"
}

# Configure app roles
configure_app_roles() {
    log_step "Configuring app roles..."
    
    # Generate UUIDs for roles
    ADMIN_ROLE_ID=$(uuidgen | tr '[:upper:]' '[:lower:]')
    USER_ROLE_ID=$(uuidgen | tr '[:upper:]' '[:lower:]')
    READER_ROLE_ID=$(uuidgen | tr '[:upper:]' '[:lower:]')
    
    # Define app roles
    APP_ROLES='[
        {
            "allowedMemberTypes": ["User", "Application"],
            "description": "MCP Administrators have full access to all MCP services",
            "displayName": "MCP Administrator",
            "id": "'$ADMIN_ROLE_ID'",
            "isEnabled": true,
            "value": "mcp.admin"
        },
        {
            "allowedMemberTypes": ["User", "Application"],
            "description": "MCP Users have standard access to MCP services",
            "displayName": "MCP User",
            "id": "'$USER_ROLE_ID'",
            "isEnabled": true,
            "value": "mcp.user"
        },
        {
            "allowedMemberTypes": ["User", "Application"],
            "description": "MCP Readers have read-only access to MCP services",
            "displayName": "MCP Reader",
            "id": "'$READER_ROLE_ID'",
            "isEnabled": true,
            "value": "mcp.reader"
        }
    ]'
    
    # Update app with roles
    az ad app update --id "$APP_ID" --app-roles "$APP_ROLES"
    
    log_info "App roles configured successfully"
}

# Grant admin consent (requires admin privileges)
grant_admin_consent() {
    if [ "$ENABLE_ADMIN_CONSENT" = "true" ]; then
        log_step "Granting admin consent..."
        
        # Check if user has admin privileges
        if az ad app permission admin-consent --id "$APP_ID" 2>/dev/null; then
            log_info "Admin consent granted successfully"
        else
            log_warning "Failed to grant admin consent. You may need admin privileges."
            log_warning "Please ask an admin to grant consent in the Azure Portal:"
            log_warning "  Azure Portal > Azure Active Directory > App registrations > $APP_NAME > API permissions > Grant admin consent"
        fi
    else
        log_info "Skipping admin consent (ENABLE_ADMIN_CONSENT=false)"
    fi
}

# Create security groups
create_security_groups() {
    log_step "Creating security groups..."
    
    # Create MCP Administrators group
    ADMIN_GROUP_JSON=$(az ad group create \
        --display-name "MCP Gateway Administrators" \
        --mail-nickname "mcp-gateway-admins" \
        --description "Administrators for MCP OAuth Gateway" 2>/dev/null || echo "{}")
    
    if [ -n "$ADMIN_GROUP_JSON" ] && [ "$ADMIN_GROUP_JSON" != "{}" ]; then
        ADMIN_GROUP_ID=$(echo "$ADMIN_GROUP_JSON" | jq -r '.id')
        log_info "Created MCP Administrators group: $ADMIN_GROUP_ID"
    else
        log_warning "MCP Administrators group may already exist"
    fi
    
    # Create MCP Users group
    USERS_GROUP_JSON=$(az ad group create \
        --display-name "MCP Gateway Users" \
        --mail-nickname "mcp-gateway-users" \
        --description "Users for MCP OAuth Gateway" 2>/dev/null || echo "{}")
    
    if [ -n "$USERS_GROUP_JSON" ] && [ "$USERS_GROUP_JSON" != "{}" ]; then
        USERS_GROUP_ID=$(echo "$USERS_GROUP_JSON" | jq -r '.id')
        log_info "Created MCP Users group: $USERS_GROUP_ID"
    else
        log_warning "MCP Users group may already exist"
    fi
}

# Configure federated credentials (optional)
configure_federated_credentials() {
    log_step "Configuring federated credentials (optional)..."
    
    read -p "Do you want to configure federated credentials for AWS? (y/n): " CONFIGURE_FEDERATION
    
    if [ "$CONFIGURE_FEDERATION" = "y" ]; then
        read -p "Enter your AWS Account ID: " AWS_ACCOUNT_ID
        read -p "Enter your Lambda execution role name: " LAMBDA_ROLE_NAME
        
        if [ -n "$AWS_ACCOUNT_ID" ] && [ -n "$LAMBDA_ROLE_NAME" ]; then
            # Create federated credential
            FEDERATION_JSON='{
                "name": "AWS-Lambda-Federation",
                "issuer": "https://cognito-identity.amazonaws.com",
                "subject": "arn:aws:iam::'$AWS_ACCOUNT_ID':role/'$LAMBDA_ROLE_NAME'",
                "audiences": ["api://AzureADTokenExchange"],
                "description": "Federated identity for AWS Lambda functions"
            }'
            
            az ad app federated-credential create \
                --id "$APP_ID" \
                --parameters "$FEDERATION_JSON"
            
            log_info "Federated credentials configured for AWS"
        else
            log_warning "Skipping federated credentials - missing AWS information"
        fi
    else
        log_info "Skipping federated credentials configuration"
    fi
}

# Generate configuration file
generate_config_file() {
    log_step "Generating configuration file..."
    
    CONFIG_JSON=$(cat <<EOF
{
  "azure": {
    "tenant_id": "$TENANT_ID",
    "client_id": "$APP_ID",
    "client_secret": "$CLIENT_SECRET",
    "object_id": "$OBJECT_ID",
    "service_principal_id": "${SP_OBJECT_ID:-}",
    "admin_group_id": "${ADMIN_GROUP_ID:-}",
    "users_group_id": "${USERS_GROUP_ID:-}"
  },
  "endpoints": {
    "authorization": "https://login.microsoftonline.com/$TENANT_ID/oauth2/v2.0/authorize",
    "token": "https://login.microsoftonline.com/$TENANT_ID/oauth2/v2.0/token",
    "openid_configuration": "https://login.microsoftonline.com/$TENANT_ID/v2.0/.well-known/openid-configuration",
    "jwks": "https://login.microsoftonline.com/$TENANT_ID/discovery/v2.0/keys",
    "graph_api": "https://graph.microsoft.com/v1.0",
    "logout": "https://login.microsoftonline.com/$TENANT_ID/oauth2/v2.0/logout"
  },
  "app_registration": {
    "name": "$APP_NAME",
    "redirect_uris": [
      "${API_GATEWAY_URL}/oauth/callback",
      "https://${API_GATEWAY_URL}/oauth/callback",
      "http://localhost:8080/callback"
    ],
    "sign_in_audience": "$SIGN_IN_AUDIENCE",
    "api_permissions": [
      "User.Read",
      "openid",
      "profile",
      "email",
      "offline_access",
      "Group.Read.All"
    ],
    "app_roles": [
      "mcp.admin",
      "mcp.user",
      "mcp.reader"
    ]
  },
  "terraform_variables": {
    "idp_type": "entra",
    "idp_tenant_id": "$TENANT_ID",
    "idp_client_id": "$APP_ID",
    "idp_client_secret": "$CLIENT_SECRET",
    "idp_auth_endpoint": "https://login.microsoftonline.com/$TENANT_ID/oauth2/v2.0/authorize",
    "idp_token_endpoint": "https://login.microsoftonline.com/$TENANT_ID/oauth2/v2.0/token"
  }
}
EOF
)
    
    echo "$CONFIG_JSON" > "$OUTPUT_FILE"
    log_info "Configuration saved to: $OUTPUT_FILE"
}

# Generate Terraform variables file
generate_terraform_vars() {
    log_step "Generating Terraform variables file..."
    
    TFVARS_FILE="entra-id.auto.tfvars"
    
    cat > "$TFVARS_FILE" <<EOF
# Auto-generated Entra ID configuration for MCP OAuth Gateway
# Generated on: $(date)

# Identity Provider Configuration
idp_type          = "entra"
idp_tenant_id     = "$TENANT_ID"
idp_client_id     = "$APP_ID"
idp_client_secret = "$CLIENT_SECRET"

# Entra ID Endpoints
idp_auth_endpoint  = "https://login.microsoftonline.com/$TENANT_ID/oauth2/v2.0/authorize"
idp_token_endpoint = "https://login.microsoftonline.com/$TENANT_ID/oauth2/v2.0/token"

# OAuth Scopes
oauth_scopes = "openid profile email offline_access"

# API Gateway Configuration
api_gateway_url = "$API_GATEWAY_URL"
EOF
    
    log_info "Terraform variables saved to: $TFVARS_FILE"
}

# Display summary
display_summary() {
    echo
    echo "========================================="
    echo -e "${GREEN}Entra ID App Registration Complete!${NC}"
    echo "========================================="
    echo
    echo "Application Details:"
    echo "  Name: $APP_NAME"
    echo "  Client ID: $APP_ID"
    echo "  Tenant ID: $TENANT_ID"
    echo "  Object ID: $OBJECT_ID"
    echo
    echo "Important URLs:"
    echo "  Authorization: https://login.microsoftonline.com/$TENANT_ID/oauth2/v2.0/authorize"
    echo "  Token: https://login.microsoftonline.com/$TENANT_ID/oauth2/v2.0/token"
    echo "  OpenID Config: https://login.microsoftonline.com/$TENANT_ID/v2.0/.well-known/openid-configuration"
    echo
    echo "Configuration Files Generated:"
    echo "  - $OUTPUT_FILE (JSON configuration)"
    echo "  - entra-id.auto.tfvars (Terraform variables)"
    echo
    echo -e "${YELLOW}IMPORTANT:${NC}"
    echo "  1. Save the client secret securely - it cannot be retrieved again!"
    echo "  2. If admin consent wasn't granted, ask an admin to grant it in Azure Portal"
    echo "  3. Copy the generated .tfvars file to your Terraform directory"
    echo "  4. Add users to the security groups in Azure Portal:"
    echo "     - MCP Gateway Administrators"
    echo "     - MCP Gateway Users"
    echo
    echo "Next Steps:"
    echo "  1. cd terraform/"
    echo "  2. terraform init"
    echo "  3. terraform apply"
    echo "========================================="
}

# Main execution
main() {
    echo "========================================="
    echo "Microsoft Entra ID Setup for MCP OAuth Gateway"
    echo "========================================="
    echo
    
    check_prerequisites
    azure_login
    get_api_gateway_url
    create_app_registration
    configure_api_permissions
    create_service_principal
    create_client_secret
    configure_app_roles
    grant_admin_consent
    create_security_groups
    configure_federated_credentials
    generate_config_file
    generate_terraform_vars
    display_summary
}

# Run main function
main