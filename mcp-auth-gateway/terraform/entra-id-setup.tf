# Microsoft Entra ID (Azure AD) App Registration for MCP OAuth Gateway
# This creates and configures an Entra ID application for OAuth/OIDC authentication

terraform {
  required_providers {
    azuread = {
      source  = "hashicorp/azuread"
      version = "~> 2.47"
    }
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.85"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.5"
    }
  }
}

# Configure the Azure AD Provider
provider "azuread" {
  tenant_id = var.azure_tenant_id
}

provider "azurerm" {
  features {}
  subscription_id = var.azure_subscription_id
  tenant_id       = var.azure_tenant_id
}

# Variables for Entra ID configuration
variable "azure_tenant_id" {
  description = "Azure AD Tenant ID"
  type        = string
}

variable "azure_subscription_id" {
  description = "Azure Subscription ID (optional, for advanced features)"
  type        = string
  default     = ""
}

variable "app_display_name" {
  description = "Display name for the Entra ID application"
  type        = string
  default     = "MCP OAuth Gateway"
}

variable "app_description" {
  description = "Description for the Entra ID application"
  type        = string
  default     = "OAuth 2.0 and OIDC authentication gateway for MCP servers on AWS"
}

variable "api_gateway_base_url" {
  description = "Base URL of the AWS API Gateway"
  type        = string
}

variable "enable_multitenant" {
  description = "Enable multi-tenant support"
  type        = bool
  default     = false
}

variable "enable_certificate_auth" {
  description = "Enable certificate-based authentication"
  type        = bool
  default     = false
}

variable "certificate_path" {
  description = "Path to certificate file for authentication"
  type        = string
  default     = ""
}

variable "enable_federated_credentials" {
  description = "Enable federated credentials for passwordless auth"
  type        = bool
  default     = false
}

variable "aws_account_id" {
  description = "AWS Account ID for federated credentials"
  type        = string
  default     = ""
}

variable "aws_lambda_role_name" {
  description = "AWS Lambda execution role name for federation"
  type        = string
  default     = ""
}

# Data source to get current Azure AD configuration
data "azuread_client_config" "current" {}

# Create the Entra ID Application
resource "azuread_application" "mcp_oauth_gateway" {
  display_name     = var.app_display_name
  description      = var.app_description
  sign_in_audience = var.enable_multitenant ? "AzureADMultipleOrgs" : "AzureADMyOrg"
  
  owners = [data.azuread_client_config.current.object_id]
  
  # Identifier URIs
  identifier_uris = ["api://mcp-oauth-gateway-${random_id.app_suffix.hex}"]
  
  # Configure OAuth2 permissions (scopes)
  api {
    mapped_claims_enabled          = true
    requested_access_token_version = 2
    
    oauth2_permission_scope {
      admin_consent_description  = "Allow the application to access MCP services on behalf of the signed-in user"
      admin_consent_display_name = "Access MCP Services"
      enabled                    = true
      id                        = random_uuid.mcp_access_scope.result
      type                      = "User"
      user_consent_description  = "Allow the application to access MCP services on your behalf"
      user_consent_display_name = "Access MCP Services"
      value                     = "mcp.access"
    }
    
    oauth2_permission_scope {
      admin_consent_description  = "Allow the application to administer MCP services"
      admin_consent_display_name = "Administer MCP Services"
      enabled                    = true
      id                        = random_uuid.mcp_admin_scope.result
      type                      = "Admin"
      user_consent_description  = "Allow the application to administer MCP services"
      user_consent_display_name = "Administer MCP Services"
      value                     = "mcp.admin"
    }
  }
  
  # App Roles
  app_role {
    allowed_member_types = ["User", "Application"]
    description         = "MCP Administrators have full access to all MCP services"
    display_name        = "MCP Administrator"
    enabled            = true
    id                 = random_uuid.admin_role.result
    value              = "mcp.admin"
  }
  
  app_role {
    allowed_member_types = ["User", "Application"]
    description         = "MCP Users have standard access to MCP services"
    display_name        = "MCP User"
    enabled            = true
    id                 = random_uuid.user_role.result
    value              = "mcp.user"
  }
  
  app_role {
    allowed_member_types = ["User", "Application"]
    description         = "MCP Readers have read-only access to MCP services"
    display_name        = "MCP Reader"
    enabled            = true
    id                 = random_uuid.reader_role.result
    value              = "mcp.reader"
  }
  
  # Required Microsoft Graph permissions
  required_resource_access {
    resource_app_id = "00000003-0000-0000-c000-000000000000" # Microsoft Graph
    
    # Delegated permissions (user sign-in)
    resource_access {
      id   = "37f7f235-527c-4136-accd-4a02d197296e" # openid
      type = "Scope"
    }
    
    resource_access {
      id   = "14dad69e-099b-42c9-810b-d002981feec1" # profile
      type = "Scope"
    }
    
    resource_access {
      id   = "64a6cdd6-aab1-4aaf-94b8-3cc8405e90d0" # email
      type = "Scope"
    }
    
    resource_access {
      id   = "e1fe6dd8-ba31-4d61-89e7-88639da4683d" # User.Read
      type = "Scope"
    }
    
    resource_access {
      id   = "7427e0e9-2fba-42fe-b0c0-848c9e6a8182" # offline_access
      type = "Scope"
    }
    
    # Optional: Group permissions
    resource_access {
      id   = "5b567255-7703-4780-807c-7be8301ae99b" # Group.Read.All
      type = "Scope"
    }
    
    # Application permissions (for service-to-service)
    resource_access {
      id   = "df021288-bdef-4463-88db-98f22de89214" # User.Read.All
      type = "Role"
    }
    
    resource_access {
      id   = "5b567255-7703-4780-807c-7be8301ae99b" # Group.Read.All
      type = "Role"
    }
  }
  
  # Single Page Application configuration (for browser-based flows)
  single_page_application {
    redirect_uris = [
      "${var.api_gateway_base_url}/oauth/callback",
      "http://localhost:8080/callback"
    ]
  }
  
  # Web application configuration
  web {
    homepage_url = var.api_gateway_base_url
    logout_url   = "${var.api_gateway_base_url}/logout"
    
    redirect_uris = [
      "${var.api_gateway_base_url}/oauth/callback",
      "https://${var.api_gateway_base_url}/oauth/callback",
      "http://localhost:8080/callback"
    ]
    
    implicit_grant {
      access_token_issuance_enabled = false
      id_token_issuance_enabled     = true
    }
  }
  
  # Optional claims configuration
  optional_claims {
    access_token {
      name = "email"
    }
    
    access_token {
      name = "family_name"
    }
    
    access_token {
      name = "given_name"
    }
    
    access_token {
      name = "upn"
    }
    
    access_token {
      name = "groups"
    }
    
    id_token {
      name = "email"
    }
    
    id_token {
      name = "family_name"
    }
    
    id_token {
      name = "given_name"
    }
    
    id_token {
      name = "preferred_username"
    }
    
    id_token {
      name = "groups"
    }
    
    saml2_token {
      name = "email"
    }
    
    saml2_token {
      name = "groups"
    }
  }
  
  # Group membership claims
  group_membership_claims = ["SecurityGroup", "ApplicationGroup"]
  
  # Prevent public client flows
  public_client {
    redirect_uris = []
  }
  
  tags = ["MCP", "OAuth", "Gateway", "AWS", "Production"]
}

# Create Service Principal for the application
resource "azuread_service_principal" "mcp_oauth_gateway" {
  client_id                    = azuread_application.mcp_oauth_gateway.client_id
  app_role_assignment_required = false
  owners                       = [data.azuread_client_config.current.object_id]
  
  tags = ["MCP", "OAuth", "Gateway", "AWS", "Production"]
}

# Create application secret
resource "azuread_application_password" "mcp_oauth_gateway" {
  application_id = azuread_application.mcp_oauth_gateway.id
  display_name   = "MCP OAuth Gateway Secret - Terraform Managed"
  
  # Rotate every 6 months
  end_date_relative = "4320h" # 180 days
  
  lifecycle {
    create_before_destroy = true
  }
}

# Optional: Certificate for authentication
resource "azuread_application_certificate" "mcp_oauth_gateway" {
  count = var.enable_certificate_auth ? 1 : 0
  
  application_id = azuread_application.mcp_oauth_gateway.id
  type          = "AsymmetricX509Cert"
  encoding      = "hex"
  value         = file(var.certificate_path)
  
  # Certificate valid for 1 year
  end_date_relative = "8760h"
}

# Optional: Federated Identity Credential for AWS
resource "azuread_application_federated_identity_credential" "aws_lambda" {
  count = var.enable_federated_credentials ? 1 : 0
  
  application_id = azuread_application.mcp_oauth_gateway.id
  display_name   = "AWS Lambda Federation"
  description    = "Federated identity for AWS Lambda functions"
  audiences      = ["api://AzureADTokenExchange"]
  issuer         = "https://cognito-identity.amazonaws.com"
  subject        = "arn:aws:iam::${var.aws_account_id}:role/${var.aws_lambda_role_name}"
}

# Create App Role Assignments for current user (admin access)
resource "azuread_app_role_assignment" "current_user_admin" {
  app_role_id         = random_uuid.admin_role.result
  principal_object_id = data.azuread_client_config.current.object_id
  resource_object_id  = azuread_service_principal.mcp_oauth_gateway.object_id
}

# Random IDs for unique identifiers
resource "random_id" "app_suffix" {
  byte_length = 4
}

resource "random_uuid" "mcp_access_scope" {}
resource "random_uuid" "mcp_admin_scope" {}
resource "random_uuid" "admin_role" {}
resource "random_uuid" "user_role" {}
resource "random_uuid" "reader_role" {}

# Grant admin consent for API permissions (requires admin privileges)
resource "azuread_service_principal_delegated_permission_grant" "microsoft_graph" {
  service_principal_object_id          = azuread_service_principal.mcp_oauth_gateway.object_id
  resource_service_principal_object_id = data.azuread_service_principal.microsoft_graph.object_id
  claim_values                         = ["openid", "profile", "email", "User.Read", "offline_access", "Group.Read.All"]
}

# Data source for Microsoft Graph Service Principal
data "azuread_service_principal" "microsoft_graph" {
  client_id = "00000003-0000-0000-c000-000000000000"
}

# Optional: Create security groups for role assignments
resource "azuread_group" "mcp_admins" {
  display_name     = "MCP Gateway Administrators"
  security_enabled = true
  
  owners = [data.azuread_client_config.current.object_id]
}

resource "azuread_group" "mcp_users" {
  display_name     = "MCP Gateway Users"
  security_enabled = true
  
  owners = [data.azuread_client_config.current.object_id]
}

# Assign groups to app roles
resource "azuread_app_role_assignment" "admins_group" {
  app_role_id         = random_uuid.admin_role.result
  principal_object_id = azuread_group.mcp_admins.object_id
  resource_object_id  = azuread_service_principal.mcp_oauth_gateway.object_id
}

resource "azuread_app_role_assignment" "users_group" {
  app_role_id         = random_uuid.user_role.result
  principal_object_id = azuread_group.mcp_users.object_id
  resource_object_id  = azuread_service_principal.mcp_oauth_gateway.object_id
}

# Outputs
output "application_id" {
  description = "The Application (client) ID"
  value       = azuread_application.mcp_oauth_gateway.client_id
}

output "tenant_id" {
  description = "The Azure AD Tenant ID"
  value       = var.azure_tenant_id
}

output "client_secret" {
  description = "The client secret for authentication"
  value       = azuread_application_password.mcp_oauth_gateway.value
  sensitive   = true
}

output "object_id" {
  description = "The Object ID of the application"
  value       = azuread_application.mcp_oauth_gateway.object_id
}

output "service_principal_id" {
  description = "The Object ID of the service principal"
  value       = azuread_service_principal.mcp_oauth_gateway.object_id
}

output "oauth_authorization_endpoint" {
  description = "OAuth 2.0 authorization endpoint"
  value       = "https://login.microsoftonline.com/${var.azure_tenant_id}/oauth2/v2.0/authorize"
}

output "oauth_token_endpoint" {
  description = "OAuth 2.0 token endpoint"
  value       = "https://login.microsoftonline.com/${var.azure_tenant_id}/oauth2/v2.0/token"
}

output "openid_configuration_endpoint" {
  description = "OpenID Connect discovery endpoint"
  value       = "https://login.microsoftonline.com/${var.azure_tenant_id}/v2.0/.well-known/openid-configuration"
}

output "microsoft_graph_endpoint" {
  description = "Microsoft Graph API endpoint"
  value       = "https://graph.microsoft.com/v1.0"
}

output "admin_group_id" {
  description = "Object ID of the MCP Administrators group"
  value       = azuread_group.mcp_admins.object_id
}

output "users_group_id" {
  description = "Object ID of the MCP Users group"
  value       = azuread_group.mcp_users.object_id
}

output "terraform_instructions" {
  description = "Instructions for using these outputs in AWS Terraform"
  value = <<-EOT
    To use these outputs in your AWS Terraform configuration:
    
    1. Add to your terraform.tfvars:
       idp_type          = "entra"
       idp_tenant_id     = "${var.azure_tenant_id}"
       idp_client_id     = "${azuread_application.mcp_oauth_gateway.client_id}"
       idp_client_secret = "${nonsensitive(azuread_application_password.mcp_oauth_gateway.value)}"
    
    2. Update your AWS Lambda environment variables with these values.
    
    3. Configure redirect URIs in Azure Portal if your API Gateway URL changes.
    
    4. Add users to the groups:
       - MCP Administrators: ${azuread_group.mcp_admins.display_name}
       - MCP Users: ${azuread_group.mcp_users.display_name}
  EOT
}