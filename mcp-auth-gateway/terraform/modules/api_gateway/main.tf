variable "name_suffix" {}
variable "api_gateway_stage" {}
variable "enable_api_gateway_logging" {}
variable "api_gateway_throttle_rate" {}
variable "api_gateway_throttle_burst" {}
variable "auth_lambda_arns" {}
variable "mcp_lambda_arns" {}
variable "custom_domain_name" {}
variable "acm_certificate_arn" {}
variable "authorizer_lambda_arn" {}
variable "authorizer_lambda_invoke_arn" {}

# API Gateway REST API
resource "aws_api_gateway_rest_api" "mcp_auth" {
  name        = "${var.name_suffix}-api"
  description = "MCP OAuth/OIDC Authentication Gateway API"
  
  endpoint_configuration {
    types = ["REGIONAL"]
  }
}

# API Gateway Authorizer
resource "aws_api_gateway_authorizer" "token_authorizer" {
  name                   = "${var.name_suffix}-authorizer"
  rest_api_id           = aws_api_gateway_rest_api.mcp_auth.id
  type                  = "TOKEN"
  authorizer_uri        = var.authorizer_lambda_invoke_arn
  authorizer_credentials = aws_iam_role.api_gateway_auth_invocation.arn
  identity_source       = "method.request.header.Authorization"
  authorizer_result_ttl_in_seconds = 300
}

# IAM role for API Gateway to invoke authorizer
resource "aws_iam_role" "api_gateway_auth_invocation" {
  name = "${var.name_suffix}-api-gateway-auth-invocation"
  
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "apigateway.amazonaws.com"
        }
      }
    ]
  })
}

resource "aws_iam_role_policy" "api_gateway_auth_invocation" {
  name = "${var.name_suffix}-api-gateway-auth-invocation"
  role = aws_iam_role.api_gateway_auth_invocation.id
  
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = "lambda:InvokeFunction"
        Resource = var.authorizer_lambda_arn
      }
    ]
  })
}

# OAuth Endpoints
resource "aws_api_gateway_resource" "authorize" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  parent_id   = aws_api_gateway_rest_api.mcp_auth.root_resource_id
  path_part   = "authorize"
}

resource "aws_api_gateway_method" "authorize" {
  rest_api_id   = aws_api_gateway_rest_api.mcp_auth.id
  resource_id   = aws_api_gateway_resource.authorize.id
  http_method   = "GET"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "authorize" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  resource_id = aws_api_gateway_resource.authorize.id
  http_method = aws_api_gateway_method.authorize.http_method
  
  integration_http_method = "POST"
  type                   = "AWS_PROXY"
  uri                    = "arn:aws:apigateway:${data.aws_region.current.name}:lambda:path/2015-03-31/functions/${var.auth_lambda_arns["authorize"]}/invocations"
}

# Token endpoint
resource "aws_api_gateway_resource" "token" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  parent_id   = aws_api_gateway_rest_api.mcp_auth.root_resource_id
  path_part   = "token"
}

resource "aws_api_gateway_method" "token" {
  rest_api_id   = aws_api_gateway_rest_api.mcp_auth.id
  resource_id   = aws_api_gateway_resource.token.id
  http_method   = "POST"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "token" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  resource_id = aws_api_gateway_resource.token.id
  http_method = aws_api_gateway_method.token.http_method
  
  integration_http_method = "POST"
  type                   = "AWS_PROXY"
  uri                    = "arn:aws:apigateway:${data.aws_region.current.name}:lambda:path/2015-03-31/functions/${var.auth_lambda_arns["token"]}/invocations"
}

# OAuth callback endpoint
resource "aws_api_gateway_resource" "oauth" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  parent_id   = aws_api_gateway_rest_api.mcp_auth.root_resource_id
  path_part   = "oauth"
}

resource "aws_api_gateway_resource" "oauth_callback" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  parent_id   = aws_api_gateway_resource.oauth.id
  path_part   = "callback"
}

resource "aws_api_gateway_method" "oauth_callback" {
  rest_api_id   = aws_api_gateway_rest_api.mcp_auth.id
  resource_id   = aws_api_gateway_resource.oauth_callback.id
  http_method   = "GET"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "oauth_callback" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  resource_id = aws_api_gateway_resource.oauth_callback.id
  http_method = aws_api_gateway_method.oauth_callback.http_method
  
  integration_http_method = "POST"
  type                   = "AWS_PROXY"
  uri                    = "arn:aws:apigateway:${data.aws_region.current.name}:lambda:path/2015-03-31/functions/${var.auth_lambda_arns["oauth_callback"]}/invocations"
}

# Registration endpoint
resource "aws_api_gateway_resource" "register" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  parent_id   = aws_api_gateway_rest_api.mcp_auth.root_resource_id
  path_part   = "register"
}

resource "aws_api_gateway_method" "register" {
  rest_api_id   = aws_api_gateway_rest_api.mcp_auth.id
  resource_id   = aws_api_gateway_resource.register.id
  http_method   = "POST"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "register" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  resource_id = aws_api_gateway_resource.register.id
  http_method = aws_api_gateway_method.register.http_method
  
  integration_http_method = "POST"
  type                   = "AWS_PROXY"
  uri                    = "arn:aws:apigateway:${data.aws_region.current.name}:lambda:path/2015-03-31/functions/${var.auth_lambda_arns["register"]}/invocations"
}

# Consent endpoint
resource "aws_api_gateway_resource" "consent" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  parent_id   = aws_api_gateway_rest_api.mcp_auth.root_resource_id
  path_part   = "consent"
}

resource "aws_api_gateway_method" "consent_get" {
  rest_api_id   = aws_api_gateway_rest_api.mcp_auth.id
  resource_id   = aws_api_gateway_resource.consent.id
  http_method   = "GET"
  authorization = "NONE"
}

resource "aws_api_gateway_method" "consent_post" {
  rest_api_id   = aws_api_gateway_rest_api.mcp_auth.id
  resource_id   = aws_api_gateway_resource.consent.id
  http_method   = "POST"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "consent_get" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  resource_id = aws_api_gateway_resource.consent.id
  http_method = aws_api_gateway_method.consent_get.http_method
  
  integration_http_method = "POST"
  type                   = "AWS_PROXY"
  uri                    = "arn:aws:apigateway:${data.aws_region.current.name}:lambda:path/2015-03-31/functions/${var.auth_lambda_arns["consent"]}/invocations"
}

resource "aws_api_gateway_integration" "consent_post" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  resource_id = aws_api_gateway_resource.consent.id
  http_method = aws_api_gateway_method.consent_post.http_method
  
  integration_http_method = "POST"
  type                   = "AWS_PROXY"
  uri                    = "arn:aws:apigateway:${data.aws_region.current.name}:lambda:path/2015-03-31/functions/${var.auth_lambda_arns["consent"]}/invocations"
}

# Well-known endpoints
resource "aws_api_gateway_resource" "well_known" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  parent_id   = aws_api_gateway_rest_api.mcp_auth.root_resource_id
  path_part   = ".well-known"
}

resource "aws_api_gateway_resource" "oauth_metadata" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  parent_id   = aws_api_gateway_resource.well_known.id
  path_part   = "oauth-authorization-server"
}

resource "aws_api_gateway_resource" "openid_config" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  parent_id   = aws_api_gateway_resource.well_known.id
  path_part   = "openid-configuration"
}

resource "aws_api_gateway_method" "oauth_metadata" {
  rest_api_id   = aws_api_gateway_rest_api.mcp_auth.id
  resource_id   = aws_api_gateway_resource.oauth_metadata.id
  http_method   = "GET"
  authorization = "NONE"
}

resource "aws_api_gateway_method" "openid_config" {
  rest_api_id   = aws_api_gateway_rest_api.mcp_auth.id
  resource_id   = aws_api_gateway_resource.openid_config.id
  http_method   = "GET"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "oauth_metadata" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  resource_id = aws_api_gateway_resource.oauth_metadata.id
  http_method = aws_api_gateway_method.oauth_metadata.http_method
  
  integration_http_method = "POST"
  type                   = "AWS_PROXY"
  uri                    = "arn:aws:apigateway:${data.aws_region.current.name}:lambda:path/2015-03-31/functions/${var.auth_lambda_arns["metadata"]}/invocations"
}

resource "aws_api_gateway_integration" "openid_config" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  resource_id = aws_api_gateway_resource.openid_config.id
  http_method = aws_api_gateway_method.openid_config.http_method
  
  integration_http_method = "POST"
  type                   = "AWS_PROXY"
  uri                    = "arn:aws:apigateway:${data.aws_region.current.name}:lambda:path/2015-03-31/functions/${var.auth_lambda_arns["metadata"]}/invocations"
}

# MCP endpoints
resource "aws_api_gateway_resource" "mcp" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  parent_id   = aws_api_gateway_rest_api.mcp_auth.root_resource_id
  path_part   = "mcp"
}

resource "aws_api_gateway_resource" "mcp_meta" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  parent_id   = aws_api_gateway_resource.mcp.id
  path_part   = "meta"
}

resource "aws_api_gateway_method" "mcp_meta" {
  rest_api_id   = aws_api_gateway_rest_api.mcp_auth.id
  resource_id   = aws_api_gateway_resource.mcp_meta.id
  http_method   = "GET"
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "mcp_meta" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  resource_id = aws_api_gateway_resource.mcp_meta.id
  http_method = aws_api_gateway_method.mcp_meta.http_method
  
  integration_http_method = "POST"
  type                   = "AWS_PROXY"
  uri                    = "arn:aws:apigateway:${data.aws_region.current.name}:lambda:path/2015-03-31/functions/${var.mcp_lambda_arns["meta"]}/invocations"
}

# MCP server endpoint (protected)
resource "aws_api_gateway_method" "mcp_server" {
  rest_api_id   = aws_api_gateway_rest_api.mcp_auth.id
  resource_id   = aws_api_gateway_resource.mcp.id
  http_method   = "POST"
  authorization = "CUSTOM"
  authorizer_id = aws_api_gateway_authorizer.token_authorizer.id
}

resource "aws_api_gateway_integration" "mcp_server" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  resource_id = aws_api_gateway_resource.mcp.id
  http_method = aws_api_gateway_method.mcp_server.http_method
  
  integration_http_method = "POST"
  type                   = "AWS_PROXY"
  uri                    = "arn:aws:apigateway:${data.aws_region.current.name}:lambda:path/2015-03-31/functions/${var.mcp_lambda_arns["hello_world_server"]}/invocations"
}

# CORS configuration for all endpoints
module "cors" {
  source = "../cors"
  
  api_id          = aws_api_gateway_rest_api.mcp_auth.id
  resource_ids    = [
    aws_api_gateway_resource.authorize.id,
    aws_api_gateway_resource.token.id,
    aws_api_gateway_resource.register.id,
    aws_api_gateway_resource.consent.id,
    aws_api_gateway_resource.oauth_callback.id,
    aws_api_gateway_resource.oauth_metadata.id,
    aws_api_gateway_resource.openid_config.id,
    aws_api_gateway_resource.mcp.id,
    aws_api_gateway_resource.mcp_meta.id
  ]
}

# API Gateway Deployment
resource "aws_api_gateway_deployment" "mcp_auth" {
  depends_on = [
    aws_api_gateway_integration.authorize,
    aws_api_gateway_integration.token,
    aws_api_gateway_integration.oauth_callback,
    aws_api_gateway_integration.register,
    aws_api_gateway_integration.consent_get,
    aws_api_gateway_integration.consent_post,
    aws_api_gateway_integration.oauth_metadata,
    aws_api_gateway_integration.openid_config,
    aws_api_gateway_integration.mcp_meta,
    aws_api_gateway_integration.mcp_server
  ]
  
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  
  lifecycle {
    create_before_destroy = true
  }
}

# API Gateway Stage
resource "aws_api_gateway_stage" "mcp_auth" {
  deployment_id = aws_api_gateway_deployment.mcp_auth.id
  rest_api_id   = aws_api_gateway_rest_api.mcp_auth.id
  stage_name    = var.api_gateway_stage
  
  xray_tracing_enabled = true
  
  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api_gateway.arn
    format = jsonencode({
      requestId      = "$context.requestId"
      ip            = "$context.identity.sourceIp"
      caller        = "$context.identity.caller"
      user          = "$context.identity.user"
      requestTime   = "$context.requestTime"
      httpMethod    = "$context.httpMethod"
      resourcePath  = "$context.resourcePath"
      status        = "$context.status"
      protocol      = "$context.protocol"
      responseLength = "$context.responseLength"
    })
  }
}

# CloudWatch Log Group for API Gateway
resource "aws_cloudwatch_log_group" "api_gateway" {
  name              = "/aws/apigateway/${var.name_suffix}"
  retention_in_days = 7
}

# Lambda permissions for API Gateway
resource "aws_lambda_permission" "api_gateway_auth" {
  for_each = var.auth_lambda_arns
  
  statement_id  = "AllowAPIGatewayInvoke-${each.key}"
  action        = "lambda:InvokeFunction"
  function_name = each.value
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.mcp_auth.execution_arn}/*/*"
}

resource "aws_lambda_permission" "api_gateway_mcp" {
  for_each = var.mcp_lambda_arns
  
  statement_id  = "AllowAPIGatewayInvoke-${each.key}"
  action        = "lambda:InvokeFunction"
  function_name = each.value
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.mcp_auth.execution_arn}/*/*"
}

# API Gateway Method Settings
resource "aws_api_gateway_method_settings" "all" {
  rest_api_id = aws_api_gateway_rest_api.mcp_auth.id
  stage_name  = aws_api_gateway_stage.mcp_auth.stage_name
  method_path = "*/*"
  
  settings {
    metrics_enabled    = true
    logging_level     = var.enable_api_gateway_logging ? "INFO" : "OFF"
    data_trace_enabled = var.enable_api_gateway_logging
    throttling_rate_limit  = var.api_gateway_throttle_rate
    throttling_burst_limit = var.api_gateway_throttle_burst
  }
}

# Data sources
data "aws_region" "current" {}

# Outputs
output "api_gateway_url" {
  value = aws_api_gateway_stage.mcp_auth.invoke_url
}

output "api_gateway_stage_url" {
  value = aws_api_gateway_stage.mcp_auth.invoke_url
}

output "api_gateway_id" {
  value = aws_api_gateway_rest_api.mcp_auth.id
}

output "api_gateway_execution_arn" {
  value = aws_api_gateway_rest_api.mcp_auth.execution_arn
}