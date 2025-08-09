variable "api_id" {
  description = "API Gateway REST API ID"
  type        = string
}

variable "resource_ids" {
  description = "List of API Gateway resource IDs to apply CORS to"
  type        = list(string)
}

# CORS OPTIONS method for each resource
resource "aws_api_gateway_method" "options" {
  for_each = toset(var.resource_ids)
  
  rest_api_id   = var.api_id
  resource_id   = each.value
  http_method   = "OPTIONS"
  authorization = "NONE"
}

# CORS OPTIONS integration
resource "aws_api_gateway_integration" "options" {
  for_each = toset(var.resource_ids)
  
  rest_api_id = var.api_id
  resource_id = each.value
  http_method = aws_api_gateway_method.options[each.value].http_method
  type        = "MOCK"
  
  request_templates = {
    "application/json" = jsonencode({
      statusCode = 200
    })
  }
}

# CORS OPTIONS method response
resource "aws_api_gateway_method_response" "options" {
  for_each = toset(var.resource_ids)
  
  rest_api_id = var.api_id
  resource_id = each.value
  http_method = aws_api_gateway_method.options[each.value].http_method
  status_code = "200"
  
  response_parameters = {
    "method.response.header.Access-Control-Allow-Headers" = true
    "method.response.header.Access-Control-Allow-Methods" = true
    "method.response.header.Access-Control-Allow-Origin"  = true
    "method.response.header.Access-Control-Max-Age"       = true
  }
  
  response_models = {
    "application/json" = "Empty"
  }
}

# CORS OPTIONS integration response
resource "aws_api_gateway_integration_response" "options" {
  for_each = toset(var.resource_ids)
  
  rest_api_id = var.api_id
  resource_id = each.value
  http_method = aws_api_gateway_method.options[each.value].http_method
  status_code = aws_api_gateway_method_response.options[each.value].status_code
  
  response_parameters = {
    "method.response.header.Access-Control-Allow-Headers" = "'Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token'"
    "method.response.header.Access-Control-Allow-Methods" = "'GET,POST,OPTIONS'"
    "method.response.header.Access-Control-Allow-Origin"  = "'*'"
    "method.response.header.Access-Control-Max-Age"       = "'86400'"
  }
}