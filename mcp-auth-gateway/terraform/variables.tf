variable "project_name" {
  description = "Name of the project"
  type        = string
  default     = "mcp-auth-gateway"
}

variable "environment" {
  description = "Environment (dev, staging, prod)"
  type        = string
  default     = "dev"
}

variable "aws_region" {
  description = "AWS region for deployment"
  type        = string
  default     = "us-east-1"
}

# OAuth Provider Configuration
variable "idp_type" {
  description = "Identity Provider type (entra, google, github, generic)"
  type        = string
  default     = "entra"
}

variable "idp_tenant_id" {
  description = "Azure Entra ID Tenant ID (if using Entra)"
  type        = string
  default     = ""
}

variable "idp_client_id" {
  description = "OAuth Client ID for the identity provider"
  type        = string
  sensitive   = true
}

variable "idp_client_secret" {
  description = "OAuth Client Secret for the identity provider"
  type        = string
  sensitive   = true
  default     = ""
}

variable "idp_auth_endpoint" {
  description = "Authorization endpoint for generic OAuth provider"
  type        = string
  default     = ""
}

variable "idp_token_endpoint" {
  description = "Token endpoint for generic OAuth provider"
  type        = string
  default     = ""
}

variable "oauth_scopes" {
  description = "OAuth scopes to request from identity provider"
  type        = string
  default     = "openid profile email"
}

# MCP Configuration
variable "mcp_server_endpoints" {
  description = "Map of MCP server endpoints to protect"
  type = map(object({
    type        = string       # lambda, ecs, eks, ec2
    endpoint    = string
    scopes      = list(string)
    description = string
  }))
  default = {
    hello_world = {
      type        = "lambda"
      endpoint    = ""
      scopes      = ["openid", "profile"]
      description = "Hello World MCP Server"
    }
  }
}

variable "allowed_scopes" {
  description = "List of allowed OAuth scopes"
  type        = list(string)
  default     = ["openid", "profile", "email", "offline_access"]
}

# Security Configuration
variable "enable_token_revocation" {
  description = "Enable token revocation endpoint"
  type        = bool
  default     = true
}

variable "enable_token_introspection" {
  description = "Enable token introspection endpoint"
  type        = bool
  default     = true
}

variable "token_expiry_seconds" {
  description = "Access token expiry in seconds"
  type        = number
  default     = 3600
}

variable "refresh_token_expiry_seconds" {
  description = "Refresh token expiry in seconds"
  type        = number
  default     = 86400
}

# API Gateway Configuration
variable "api_gateway_stage" {
  description = "API Gateway stage name"
  type        = string
  default     = "v1"
}

variable "enable_api_gateway_logging" {
  description = "Enable API Gateway logging"
  type        = bool
  default     = true
}

variable "api_gateway_throttle_rate" {
  description = "API Gateway throttle rate limit"
  type        = number
  default     = 1000
}

variable "api_gateway_throttle_burst" {
  description = "API Gateway throttle burst limit"
  type        = number
  default     = 2000
}

# Lambda Configuration
variable "lambda_runtime" {
  description = "Lambda runtime version"
  type        = string
  default     = "python3.12"
}

variable "lambda_memory_size" {
  description = "Lambda memory size in MB"
  type        = number
  default     = 256
}

variable "lambda_timeout" {
  description = "Lambda timeout in seconds"
  type        = number
  default     = 30
}

# DynamoDB Configuration
variable "dynamodb_billing_mode" {
  description = "DynamoDB billing mode (PAY_PER_REQUEST or PROVISIONED)"
  type        = string
  default     = "PAY_PER_REQUEST"
}

variable "dynamodb_read_capacity" {
  description = "DynamoDB read capacity units (if PROVISIONED)"
  type        = number
  default     = 5
}

variable "dynamodb_write_capacity" {
  description = "DynamoDB write capacity units (if PROVISIONED)"
  type        = number
  default     = 5
}

# Monitoring Configuration
variable "enable_xray_tracing" {
  description = "Enable AWS X-Ray tracing for Lambda functions"
  type        = bool
  default     = true
}

variable "cloudwatch_retention_days" {
  description = "CloudWatch log retention in days"
  type        = number
  default     = 7
}

# Custom Domain Configuration
variable "custom_domain_name" {
  description = "Custom domain name for API Gateway"
  type        = string
  default     = ""
}

variable "acm_certificate_arn" {
  description = "ACM certificate ARN for custom domain"
  type        = string
  default     = ""
}

# Tags
variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default = {
    Terraform   = "true"
    Project     = "mcp-auth-gateway"
    Environment = "dev"
  }
}