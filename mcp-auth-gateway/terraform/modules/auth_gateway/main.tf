variable "name_suffix" {}
variable "lambda_runtime" {}
variable "lambda_timeout" {}
variable "lambda_memory_size" {}
variable "lambda_exec_role" {}
variable "lambda_layer_arn" {}
variable "environment_variables" {}
variable "enable_xray_tracing" {}
variable "cloudwatch_retention_days" {}

locals {
  auth_functions = {
    authorize = {
      handler = "authorize.lambda_handler"
      source  = "../../../lambdas/auth/authorize.py"
    }
    token = {
      handler = "token.lambda_handler"
      source  = "../../../lambdas/auth/token.py"
    }
    oauth_callback = {
      handler = "oauth_callback.lambda_handler"
      source  = "../../../lambdas/auth/oauth_callback.py"
    }
    metadata = {
      handler = "metadata.lambda_handler"
      source  = "../../../lambdas/auth/metadata.py"
    }
    register = {
      handler = "register.lambda_handler"
      source  = "../../../lambdas/auth/register.py"
    }
    validate = {
      handler = "validate.lambda_handler"
      source  = "../../../lambdas/auth/validate.py"
    }
    consent = {
      handler = "consent.lambda_handler"
      source  = "../../../lambdas/auth/consent.py"
    }
  }
}

# Create zip files for Lambda functions
data "archive_file" "auth_lambda_zips" {
  for_each = local.auth_functions
  
  type        = "zip"
  source_file = each.value.source
  output_path = "${path.module}/zips/${each.key}.zip"
}

# Create Lambda functions
resource "aws_lambda_function" "auth_functions" {
  for_each = local.auth_functions
  
  filename         = data.archive_file.auth_lambda_zips[each.key].output_path
  function_name    = "${var.name_suffix}-${each.key}"
  role            = var.lambda_exec_role
  handler         = each.value.handler
  source_code_hash = data.archive_file.auth_lambda_zips[each.key].output_base64sha256
  runtime         = var.lambda_runtime
  timeout         = var.lambda_timeout
  memory_size     = var.lambda_memory_size
  
  layers = [var.lambda_layer_arn]
  
  environment {
    variables = var.environment_variables
  }
  
  tracing_config {
    mode = var.enable_xray_tracing ? "Active" : "PassThrough"
  }
}

# CloudWatch Log Groups
resource "aws_cloudwatch_log_group" "auth_functions" {
  for_each = local.auth_functions
  
  name              = "/aws/lambda/${var.name_suffix}-${each.key}"
  retention_in_days = var.cloudwatch_retention_days
}

# Outputs
output "lambda_function_arns" {
  value = {
    for k, v in aws_lambda_function.auth_functions : k => v.arn
  }
}

output "lambda_function_names" {
  value = {
    for k, v in aws_lambda_function.auth_functions : k => v.function_name
  }
}

output "validate_lambda_arn" {
  value = aws_lambda_function.auth_functions["validate"].arn
}

output "validate_lambda_invoke_arn" {
  value = aws_lambda_function.auth_functions["validate"].invoke_arn
}