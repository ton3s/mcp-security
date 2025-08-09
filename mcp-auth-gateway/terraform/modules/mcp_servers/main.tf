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
  mcp_functions = {
    hello_world_server = {
      handler = "hello_world_server.lambda_handler"
      source  = "../../../lambdas/mcp/hello_world_server.py"
    }
    meta = {
      handler = "meta.lambda_handler"
      source  = "../../../lambdas/mcp/meta.py"
    }
  }
}

# Create zip files for Lambda functions
data "archive_file" "mcp_lambda_zips" {
  for_each = local.mcp_functions
  
  type        = "zip"
  source_file = each.value.source
  output_path = "${path.module}/zips/${each.key}.zip"
}

# Create Lambda functions
resource "aws_lambda_function" "mcp_functions" {
  for_each = local.mcp_functions
  
  filename         = data.archive_file.mcp_lambda_zips[each.key].output_path
  function_name    = "${var.name_suffix}-mcp-${each.key}"
  role            = var.lambda_exec_role
  handler         = each.value.handler
  source_code_hash = data.archive_file.mcp_lambda_zips[each.key].output_base64sha256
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
resource "aws_cloudwatch_log_group" "mcp_functions" {
  for_each = local.mcp_functions
  
  name              = "/aws/lambda/${var.name_suffix}-mcp-${each.key}"
  retention_in_days = var.cloudwatch_retention_days
}

# Outputs
output "lambda_function_arns" {
  value = {
    for k, v in aws_lambda_function.mcp_functions : k => v.arn
  }
}

output "lambda_function_names" {
  value = {
    for k, v in aws_lambda_function.mcp_functions : "mcp_${k}" => v.function_name
  }
}