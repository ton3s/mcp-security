terraform {
  required_version = ">= 1.0"
  
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.5"
    }
  }
}

provider "aws" {
  region = var.aws_region
  
  default_tags {
    tags = var.tags
  }
}

# Generate random suffix for unique resource names
resource "random_id" "suffix" {
  byte_length = 4
}

locals {
  name_suffix = "${var.project_name}-${var.environment}-${random_id.suffix.hex}"
  
  # Lambda environment variables
  lambda_env_vars = {
    ENVIRONMENT              = var.environment
    API_GATEWAY_URL         = module.api_gateway.api_gateway_url
    IDP_TYPE                = var.idp_type
    IDP_TENANT_ID           = var.idp_tenant_id
    IDP_CLIENT_ID           = var.idp_client_id
    IDP_CLIENT_SECRET       = var.idp_client_secret
    IDP_AUTH_ENDPOINT       = var.idp_auth_endpoint
    IDP_TOKEN_ENDPOINT      = var.idp_token_endpoint
    OAUTH_CALLBACK_URI      = "${module.api_gateway.api_gateway_url}/oauth/callback"
    OAUTH_SCOPES           = var.oauth_scopes
    ENABLE_TOKEN_REVOCATION = tostring(var.enable_token_revocation)
    ENABLE_TOKEN_INTROSPECTION = tostring(var.enable_token_introspection)
    TOKEN_EXPIRY_SECONDS    = tostring(var.token_expiry_seconds)
    REFRESH_TOKEN_EXPIRY_SECONDS = tostring(var.refresh_token_expiry_seconds)
  }
}

# DynamoDB table for auth data storage
resource "aws_dynamodb_table" "auth_store" {
  name           = "${local.name_suffix}-auth-store"
  billing_mode   = var.dynamodb_billing_mode
  hash_key       = "pk"
  
  attribute {
    name = "pk"
    type = "S"
  }
  
  ttl {
    attribute_name = "ttl"
    enabled        = true
  }
  
  dynamic "provisioned_throughput" {
    for_each = var.dynamodb_billing_mode == "PROVISIONED" ? [1] : []
    content {
      read_capacity  = var.dynamodb_read_capacity
      write_capacity = var.dynamodb_write_capacity
    }
  }
  
  point_in_time_recovery {
    enabled = var.environment == "prod" ? true : false
  }
  
  server_side_encryption {
    enabled = true
  }
  
  tags = {
    Name = "${local.name_suffix}-auth-store"
  }
}

# Secrets Manager for encryption keys
resource "aws_secretsmanager_secret" "encryption_key" {
  name = "${local.name_suffix}-encryption-key"
  
  tags = {
    Name = "${local.name_suffix}-encryption-key"
  }
}

resource "aws_secretsmanager_secret_version" "encryption_key" {
  secret_id = aws_secretsmanager_secret.encryption_key.id
  secret_string = base64encode(random_id.encryption_key.b)
}

resource "random_id" "encryption_key" {
  byte_length = 32
}

resource "aws_secretsmanager_secret" "jwt_secret" {
  name = "${local.name_suffix}-jwt-secret"
  
  tags = {
    Name = "${local.name_suffix}-jwt-secret"
  }
}

resource "aws_secretsmanager_secret_version" "jwt_secret" {
  secret_id = aws_secretsmanager_secret.jwt_secret.id
  secret_string = random_password.jwt_secret.result
}

resource "random_password" "jwt_secret" {
  length  = 64
  special = true
}

# Lambda execution role
resource "aws_iam_role" "lambda_exec" {
  name = "${local.name_suffix}-lambda-exec"
  
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      }
    ]
  })
}

# Lambda execution policy
resource "aws_iam_role_policy" "lambda_exec" {
  name = "${local.name_suffix}-lambda-exec-policy"
  role = aws_iam_role.lambda_exec.id
  
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:${var.aws_region}:*:*"
      },
      {
        Effect = "Allow"
        Action = [
          "dynamodb:PutItem",
          "dynamodb:GetItem",
          "dynamodb:DeleteItem",
          "dynamodb:Query",
          "dynamodb:Scan"
        ]
        Resource = aws_dynamodb_table.auth_store.arn
      },
      {
        Effect = "Allow"
        Action = [
          "secretsmanager:GetSecretValue"
        ]
        Resource = [
          aws_secretsmanager_secret.encryption_key.arn,
          aws_secretsmanager_secret.jwt_secret.arn
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "kms:Decrypt",
          "kms:Encrypt"
        ]
        Resource = "*"
      }
    ]
  })
}

# Attach AWS managed policy for X-Ray tracing
resource "aws_iam_role_policy_attachment" "lambda_xray" {
  count      = var.enable_xray_tracing ? 1 : 0
  role       = aws_iam_role.lambda_exec.name
  policy_arn = "arn:aws:iam::aws:policy/AWSXRayDaemonWriteAccess"
}

# Lambda layer for shared dependencies
resource "aws_lambda_layer_version" "auth_dependencies" {
  filename            = "lambda_layer.zip"
  layer_name          = "${local.name_suffix}-auth-deps"
  compatible_runtimes = [var.lambda_runtime]
  
  lifecycle {
    ignore_changes = [filename]
  }
}

# Auth Gateway Module
module "auth_gateway" {
  source = "./modules/auth_gateway"
  
  name_suffix         = local.name_suffix
  lambda_runtime      = var.lambda_runtime
  lambda_timeout      = var.lambda_timeout
  lambda_memory_size  = var.lambda_memory_size
  lambda_exec_role    = aws_iam_role.lambda_exec.arn
  lambda_layer_arn    = aws_lambda_layer_version.auth_dependencies.arn
  environment_variables = local.lambda_env_vars
  enable_xray_tracing = var.enable_xray_tracing
  cloudwatch_retention_days = var.cloudwatch_retention_days
}

# MCP Servers Module
module "mcp_servers" {
  source = "./modules/mcp_servers"
  
  name_suffix         = local.name_suffix
  lambda_runtime      = var.lambda_runtime
  lambda_timeout      = var.lambda_timeout
  lambda_memory_size  = var.lambda_memory_size
  lambda_exec_role    = aws_iam_role.lambda_exec.arn
  lambda_layer_arn    = aws_lambda_layer_version.auth_dependencies.arn
  environment_variables = local.lambda_env_vars
  enable_xray_tracing = var.enable_xray_tracing
  cloudwatch_retention_days = var.cloudwatch_retention_days
}

# API Gateway Module
module "api_gateway" {
  source = "./modules/api_gateway"
  
  name_suffix               = local.name_suffix
  api_gateway_stage        = var.api_gateway_stage
  enable_api_gateway_logging = var.enable_api_gateway_logging
  api_gateway_throttle_rate = var.api_gateway_throttle_rate
  api_gateway_throttle_burst = var.api_gateway_throttle_burst
  
  # Lambda function ARNs
  auth_lambda_arns = module.auth_gateway.lambda_function_arns
  mcp_lambda_arns  = module.mcp_servers.lambda_function_arns
  
  # Custom domain configuration
  custom_domain_name  = var.custom_domain_name
  acm_certificate_arn = var.acm_certificate_arn
  
  # Authorizer
  authorizer_lambda_arn = module.auth_gateway.validate_lambda_arn
  authorizer_lambda_invoke_arn = module.auth_gateway.validate_lambda_invoke_arn
}