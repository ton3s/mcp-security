# Deployment Guide

This guide provides step-by-step instructions for deploying the MCP OAuth/OIDC Authentication Gateway on AWS.

## Prerequisites

### Required Tools

- **Terraform** >= 1.0
- **AWS CLI** >= 2.0
- **Python** 3.12
- **pip** for Python package management
- **zip** command-line tool

### AWS Account Setup

1. **IAM Permissions**: Ensure your AWS user/role has permissions for:
   - Lambda (create, update, invoke)
   - API Gateway (full access)
   - DynamoDB (create tables, read/write)
   - Secrets Manager (create, read secrets)
   - IAM (create roles and policies)
   - CloudWatch (logs and metrics)

2. **AWS CLI Configuration**:
```bash
aws configure
# Enter your AWS Access Key ID
# Enter your AWS Secret Access Key
# Enter your default region (e.g., us-east-1)
```

## Step 1: Prepare Lambda Dependencies

### Create Lambda Layer

```bash
# Create a directory for dependencies
mkdir -p lambda-layer/python

# Install required Python packages
pip install -t lambda-layer/python \
  PyJWT==2.8.0 \
  cryptography==41.0.7 \
  requests==2.31.0 \
  boto3==1.34.0

# Create the layer zip file
cd lambda-layer
zip -r ../lambda_layer.zip .
cd ..
```

### Package Shared Utilities

```bash
# Copy shared utilities to layer
cp lambdas/shared/*.py lambda-layer/python/

# Recreate the zip with utilities
cd lambda-layer
zip -r ../lambda_layer.zip .
cd ..
```

## Step 2: Configure Identity Provider

### Option A: Azure Entra ID

1. **Register Application in Azure**:
   - Go to Azure Portal > Azure Active Directory > App registrations
   - Click "New registration"
   - Set redirect URI to: `https://{your-api-gateway-url}/oauth/callback`
   - Note the Application (client) ID and Directory (tenant) ID

2. **Create Client Secret**:
   - Go to Certificates & secrets
   - Click "New client secret"
   - Save the secret value securely

3. **Configure API Permissions**:
   - Add Microsoft Graph permissions: `openid`, `profile`, `email`
   - Grant admin consent if required

### Option B: Google OAuth

1. **Create OAuth 2.0 Credentials**:
   - Go to Google Cloud Console > APIs & Services > Credentials
   - Create OAuth 2.0 Client ID
   - Set authorized redirect URI

2. **Note credentials**:
   - Client ID
   - Client Secret

### Option C: Generic OAuth Provider

Configure any OAuth 2.0 provider by specifying:
- Authorization endpoint
- Token endpoint
- Client credentials

## Step 3: Configure Terraform Variables

### Create terraform.tfvars

```hcl
# terraform/terraform.tfvars

# Basic Configuration
aws_region  = "us-east-1"
environment = "production"
project_name = "mcp-auth-gateway"

# Identity Provider Configuration
idp_type          = "entra"  # Options: entra, google, github, generic
idp_tenant_id     = "your-tenant-id"  # For Azure Entra ID
idp_client_id     = "your-client-id"
idp_client_secret = "your-client-secret"

# For generic providers
# idp_auth_endpoint  = "https://provider.com/authorize"
# idp_token_endpoint = "https://provider.com/token"

# OAuth Scopes
oauth_scopes = "openid profile email"

# Token Configuration
token_expiry_seconds         = 3600   # 1 hour
refresh_token_expiry_seconds = 86400  # 24 hours

# API Gateway Configuration
api_gateway_stage          = "v1"
enable_api_gateway_logging = true
api_gateway_throttle_rate  = 1000
api_gateway_throttle_burst = 2000

# Lambda Configuration
lambda_runtime     = "python3.12"
lambda_memory_size = 256
lambda_timeout     = 30

# DynamoDB Configuration
dynamodb_billing_mode = "PAY_PER_REQUEST"  # or "PROVISIONED"

# Monitoring
enable_xray_tracing       = true
cloudwatch_retention_days = 30

# Custom Domain (Optional)
# custom_domain_name  = "api.yourdomain.com"
# acm_certificate_arn = "arn:aws:acm:..."

# Tags
tags = {
  Environment = "production"
  Project     = "mcp-auth-gateway"
  ManagedBy   = "terraform"
  Owner       = "your-team"
}
```

### Sensitive Variables (Alternative)

For production, use environment variables:

```bash
export TF_VAR_idp_client_id="your-client-id"
export TF_VAR_idp_client_secret="your-client-secret"
```

## Step 4: Deploy Infrastructure

### Initialize Terraform

```bash
cd terraform
terraform init
```

### Review Deployment Plan

```bash
terraform plan
```

Review the output to ensure:
- Correct number of resources will be created
- Resource names are as expected
- No unintended deletions

### Apply Configuration

```bash
terraform apply
```

Type `yes` when prompted to confirm.

### Save Outputs

```bash
# Save important URLs
terraform output -json > deployment-outputs.json

# Get specific values
export API_GATEWAY_URL=$(terraform output -raw api_gateway_url)
echo "API Gateway URL: $API_GATEWAY_URL"
```

## Step 5: Post-Deployment Configuration

### Update Identity Provider Redirect URI

1. Go to your identity provider settings
2. Update the redirect URI to: `{api_gateway_url}/oauth/callback`
3. Save changes

### Test Endpoints

```bash
# Test metadata endpoint
curl -s ${API_GATEWAY_URL}/.well-known/oauth-authorization-server | jq .

# Test MCP metadata
curl -s ${API_GATEWAY_URL}/mcp/meta | jq .
```

### Register a Test Client

```bash
curl -X POST ${API_GATEWAY_URL}/register \
  -H "Content-Type: application/json" \
  -d '{
    "client_name": "Test Client",
    "redirect_uris": ["http://localhost:8080/callback"]
  }' | jq .
```

## Step 6: Configure Custom Domain (Optional)

### Request ACM Certificate

```bash
aws acm request-certificate \
  --domain-name api.yourdomain.com \
  --validation-method DNS
```

### Update Terraform Configuration

```hcl
custom_domain_name  = "api.yourdomain.com"
acm_certificate_arn = "arn:aws:acm:region:account:certificate/id"
```

### Apply Changes

```bash
terraform apply
```

### Update DNS Records

Add CNAME record pointing to API Gateway domain name.

## Step 7: Enable Monitoring

### CloudWatch Dashboard

Create a dashboard for monitoring:

```bash
aws cloudwatch put-dashboard \
  --dashboard-name MCP-Auth-Gateway \
  --dashboard-body file://cloudwatch-dashboard.json
```

### Set Up Alarms

```bash
# High error rate alarm
aws cloudwatch put-metric-alarm \
  --alarm-name mcp-auth-high-errors \
  --alarm-description "Alert when error rate is high" \
  --metric-name 4XXError \
  --namespace AWS/ApiGateway \
  --statistic Sum \
  --period 300 \
  --threshold 10 \
  --comparison-operator GreaterThanThreshold \
  --evaluation-periods 2
```

### Enable X-Ray Tracing

Already configured if `enable_xray_tracing = true` in terraform.tfvars.

## Step 8: Security Hardening

### Rotate Secrets

```bash
# Rotate JWT secret
aws secretsmanager rotate-secret \
  --secret-id mcp-auth-gateway-prod-jwt-secret

# Rotate encryption key
aws secretsmanager rotate-secret \
  --secret-id mcp-auth-gateway-prod-encryption-key
```

### Configure WAF (Optional)

```bash
# Create WAF ACL for API Gateway
aws wafv2 create-web-acl \
  --name mcp-auth-gateway-acl \
  --scope REGIONAL \
  --default-action Block={} \
  --rules file://waf-rules.json
```

### Enable API Gateway Private Endpoints (Optional)

For internal-only access, configure VPC endpoints.

## Step 9: Backup and Disaster Recovery

### DynamoDB Backups

```bash
# Enable point-in-time recovery
aws dynamodb update-continuous-backups \
  --table-name mcp-auth-gateway-prod-auth-store \
  --point-in-time-recovery-specification PointInTimeRecoveryEnabled=true
```

### Infrastructure State Backup

```bash
# Configure S3 backend for Terraform state
terraform {
  backend "s3" {
    bucket = "your-terraform-state-bucket"
    key    = "mcp-auth-gateway/terraform.tfstate"
    region = "us-east-1"
    encrypt = true
    dynamodb_table = "terraform-state-lock"
  }
}
```

## Step 10: Validation

### Run Test Suite

```bash
cd ../tests
chmod +x *.sh

# Test OAuth flow
./test_oauth_flow.sh

# Test GitHub Copilot integration
./test_github_copilot.sh

# Test MCP server
./test_mcp_server.sh
```

### Performance Testing

```bash
# Install artillery for load testing
npm install -g artillery

# Run load test
artillery quick \
  --count 10 \
  --num 100 \
  ${API_GATEWAY_URL}/mcp/meta
```

## Rollback Procedure

If deployment fails:

```bash
# Rollback to previous version
terraform apply -target=module.api_gateway -replace=module.api_gateway

# Or complete rollback
terraform destroy
```

## Troubleshooting

### Common Deployment Issues

1. **Lambda deployment fails**:
   - Check zip file exists: `ls -la lambda_layer.zip`
   - Verify Python version compatibility

2. **API Gateway errors**:
   - Check Lambda permissions
   - Verify integration configurations

3. **DynamoDB issues**:
   - Check IAM roles have DynamoDB permissions
   - Verify table names in Lambda environment variables

4. **Secrets Manager access denied**:
   - Ensure Lambda role has secretsmanager:GetSecretValue permission

### Debug Commands

```bash
# Check Lambda logs
aws logs tail /aws/lambda/mcp-auth-gateway-prod-authorize --follow

# Test Lambda directly
aws lambda invoke \
  --function-name mcp-auth-gateway-prod-metadata \
  --payload '{"httpMethod":"GET","path":"/.well-known/oauth-authorization-server"}' \
  response.json

# Check API Gateway logs
aws logs tail /aws/apigateway/mcp-auth-gateway-prod --follow
```

## Maintenance

### Regular Tasks

- **Weekly**: Review CloudWatch logs and metrics
- **Monthly**: Rotate secrets and credentials
- **Quarterly**: Update Lambda runtime and dependencies
- **Annually**: Review and update identity provider configuration

### Updating the Deployment

```bash
# Update Lambda code
cd ../lambdas
# Make changes to Python files

# Redeploy
cd ../terraform
terraform apply -target=module.auth_gateway
terraform apply -target=module.mcp_servers
```

## Support

For issues or questions:
1. Check CloudWatch logs
2. Review error messages in API responses
3. Consult the troubleshooting section
4. Open an issue in the repository