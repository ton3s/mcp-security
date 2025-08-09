output "api_gateway_url" {
  description = "The URL of the API Gateway"
  value       = module.api_gateway.api_gateway_url
}

output "api_gateway_stage_url" {
  description = "The stage URL of the API Gateway"
  value       = module.api_gateway.api_gateway_stage_url
}

output "oauth_endpoints" {
  description = "OAuth 2.0 endpoints"
  value = {
    authorization = "${module.api_gateway.api_gateway_url}/authorize"
    token        = "${module.api_gateway.api_gateway_url}/token"
    registration = "${module.api_gateway.api_gateway_url}/register"
    metadata     = "${module.api_gateway.api_gateway_url}/.well-known/oauth-authorization-server"
    openid_config = "${module.api_gateway.api_gateway_url}/.well-known/openid-configuration"
    consent      = "${module.api_gateway.api_gateway_url}/consent"
    callback     = "${module.api_gateway.api_gateway_url}/oauth/callback"
  }
}

output "mcp_endpoints" {
  description = "MCP server endpoints"
  value = {
    meta         = "${module.api_gateway.api_gateway_url}/mcp/meta"
    hello_world  = "${module.api_gateway.api_gateway_url}/mcp"
  }
}

output "dynamodb_table_name" {
  description = "Name of the DynamoDB table for auth storage"
  value       = aws_dynamodb_table.auth_store.name
}

output "lambda_function_names" {
  description = "Names of all Lambda functions"
  value = merge(
    module.auth_gateway.lambda_function_names,
    module.mcp_servers.lambda_function_names
  )
}

output "custom_domain_url" {
  description = "Custom domain URL if configured"
  value       = var.custom_domain_name != "" ? "https://${var.custom_domain_name}" : "Not configured"
}

output "deployment_region" {
  description = "AWS region where the solution is deployed"
  value       = var.aws_region
}

output "environment" {
  description = "Deployment environment"
  value       = var.environment
}

output "github_copilot_config" {
  description = "Configuration for GitHub Copilot MCP integration"
  value = {
    mcp_server_url = "${module.api_gateway.api_gateway_url}/mcp"
    auth_server    = module.api_gateway.api_gateway_url
    metadata_url   = "${module.api_gateway.api_gateway_url}/mcp/meta"
    client_registration_url = "${module.api_gateway.api_gateway_url}/register"
    required_scopes = ["openid", "profile", "email"]
    pkce_required  = true
    code_challenge_methods = ["S256"]
  }
}