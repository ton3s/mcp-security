# Microsoft Entra ID Setup Guide for MCP OAuth Gateway

This guide provides comprehensive instructions for configuring Microsoft Entra ID (formerly Azure AD) as the identity provider for the MCP OAuth/OIDC Authentication Gateway.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [App Registration](#app-registration)
3. [API Permissions Configuration](#api-permissions-configuration)
4. [Authentication Methods](#authentication-methods)
5. [Token Configuration](#token-configuration)
6. [Federated Identity for AWS](#federated-identity-for-aws)
7. [Advanced Security Features](#advanced-security-features)
8. [Testing and Validation](#testing-and-validation)
9. [Troubleshooting](#troubleshooting)

## Prerequisites

### Required Access
- Azure Portal access with Application Administrator or Global Administrator role
- Azure subscription (for advanced features)
- AWS account with IAM permissions

### Tools
- Azure CLI (optional, for automation)
- PowerShell with AzureAD module (optional)
- Terraform with AzureAD provider (optional)

## App Registration

### Step 1: Create New App Registration

1. **Navigate to Azure Portal**
   - Go to [https://portal.azure.com](https://portal.azure.com)
   - Navigate to **Azure Active Directory** → **App registrations**
   - Click **New registration**

2. **Basic Information**
   ```
   Name: MCP OAuth Gateway
   Supported account types: 
     □ Single tenant (your organization only)
     ☑ Multitenant (any Azure AD directory)
     □ Multitenant + personal Microsoft accounts
     □ Personal Microsoft accounts only
   ```

3. **Redirect URI Configuration**
   - Platform: **Web**
   - Redirect URIs:
     ```
     https://your-api-gateway.execute-api.region.amazonaws.com/v1/oauth/callback
     https://your-custom-domain.com/oauth/callback (if using custom domain)
     http://localhost:8080/callback (for development)
     ```

4. **Save and Note IDs**
   - Application (client) ID: `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`
   - Directory (tenant) ID: `yyyyyyyy-yyyy-yyyy-yyyy-yyyyyyyyyyyy`

### Step 2: Configure Authentication

1. **Go to Authentication**
   - Navigate to your app → **Authentication**
   - Under **Platform configurations**, ensure Web platform is configured

2. **Advanced Settings**
   ```
   Access tokens: ☑ (for implicit flow, optional)
   ID tokens: ☑ (required for OpenID Connect)
   
   Allow public client flows: No
   
   Supported account types: Verify your selection
   ```

3. **Front-channel Logout URL** (optional)
   ```
   https://your-api-gateway.execute-api.region.amazonaws.com/v1/logout
   ```

### Step 3: Create Client Secret

1. **Navigate to Certificates & Secrets**
   - Go to your app → **Certificates & secrets**
   - Click **New client secret**

2. **Create Secret**
   ```
   Description: MCP OAuth Gateway Secret
   Expires: 24 months (or custom)
   ```

3. **IMPORTANT: Copy the Secret Value**
   ```
   Secret ID: aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa
   Value: [Copy this immediately - it won't be shown again]
   ```

## API Permissions Configuration

### Required Permissions

1. **Microsoft Graph Permissions**

   Navigate to **API permissions** → **Add a permission** → **Microsoft Graph**

   **Delegated Permissions** (User sign-in required):
   - `openid` - Sign users in
   - `profile` - View users' basic profile
   - `email` - View users' email address
   - `User.Read` - Sign in and read user profile
   - `offline_access` - Maintain access to data (for refresh tokens)

   **Optional Delegated Permissions**:
   - `User.ReadBasic.All` - Read all users' basic profiles
   - `Group.Read.All` - Read all groups
   - `Directory.Read.All` - Read directory data

2. **Application Permissions** (For service-to-service):
   - `User.Read.All` - Read all users' full profiles
   - `Group.Read.All` - Read all groups
   - `Application.Read.All` - Read all applications

3. **Grant Admin Consent**
   - Click **Grant admin consent for [Your Organization]**
   - Confirm the consent dialog

### Custom API Permissions (Optional)

If you have custom APIs in Azure:

1. **Add Custom API**
   ```
   API permissions → Add a permission → My APIs
   Select your API
   Choose required scopes
   ```

2. **Define Custom Scopes**
   ```
   Expose an API → Add a scope
   Scope name: mcp.access
   Who can consent: Admins and users
   Admin consent display name: Access MCP Services
   Admin consent description: Allow access to MCP services
   ```

## Authentication Methods

### Option 1: Client Secret (Simplest)

Already configured in Step 3 above. Use in Terraform:

```hcl
variable "idp_client_secret" {
  description = "Entra ID Client Secret"
  type        = string
  sensitive   = true
}
```

### Option 2: Certificate Authentication (More Secure)

1. **Generate Certificate**
   ```bash
   # Generate private key
   openssl genrsa -out mcp-gateway.key 2048
   
   # Generate certificate
   openssl req -new -x509 -key mcp-gateway.key -out mcp-gateway.crt -days 365 \
     -subj "/CN=MCP OAuth Gateway"
   
   # Convert to PFX (for upload)
   openssl pkcs12 -export -out mcp-gateway.pfx -inkey mcp-gateway.key -in mcp-gateway.crt
   ```

2. **Upload Certificate**
   - Go to **Certificates & secrets** → **Certificates**
   - Upload `mcp-gateway.crt`
   - Note the thumbprint

3. **Use in Lambda**
   ```python
   # Store private key in AWS Secrets Manager
   # Use for client assertion in token requests
   ```

### Option 3: Federated Credentials (Passwordless)

1. **Add Federated Credential**
   - Go to **Certificates & secrets** → **Federated credentials**
   - Click **Add credential**

2. **Configure AWS Federation**
   ```
   Federated credential scenario: Other
   Issuer: https://cognito-identity.amazonaws.com
   Subject identifier: arn:aws:iam::account-id:role/role-name
   Name: AWS-Lambda-Federation
   Description: Federation for Lambda functions
   Audience: api://AzureADTokenExchange
   ```

## Token Configuration

### Configure Optional Claims

1. **Navigate to Token Configuration**
   - Go to your app → **Token configuration**
   - Click **Add optional claim**

2. **ID Token Claims**
   - `email`
   - `family_name`
   - `given_name`
   - `preferred_username`
   - `upn`

3. **Access Token Claims**
   - `email`
   - `groups` (if using group-based authorization)
   - `roles` (if using app roles)

### Configure App Roles

1. **Define Roles**
   - Go to **App roles** → **Create app role**
   
   ```
   Display name: MCP Administrator
   Value: mcp.admin
   Description: Full access to MCP services
   Allowed member types: Users/Groups
   ```

   ```
   Display name: MCP User
   Value: mcp.user
   Description: Standard access to MCP services
   Allowed member types: Users/Groups
   ```

2. **Assign Roles**
   - Go to **Enterprise applications** → Find your app
   - **Users and groups** → **Add user/group**
   - Assign appropriate roles

### Token Lifetime Policies

1. **Create Policy** (using PowerShell)
   ```powershell
   Connect-AzureAD
   
   $policy = New-AzureADPolicy -Definition @('
   {
     "TokenLifetimePolicy": {
       "Version": 1,
       "AccessTokenLifetime": "01:00:00",
       "RefreshTokenLifetime": "14.00:00:00",
       "MaxAgeSingleFactor": "14.00:00:00"
     }
   }') -DisplayName "MCP Token Policy" -Type "TokenLifetimePolicy"
   ```

2. **Apply to App**
   ```powershell
   $sp = Get-AzureADServicePrincipal -Filter "DisplayName eq 'MCP OAuth Gateway'"
   Add-AzureADServicePrincipalPolicy -Id $sp.ObjectId -RefId $policy.Id
   ```

## Federated Identity for AWS

### Setup Workload Identity Federation

1. **Create Identity Provider in AWS**
   ```bash
   aws iam create-open-id-connect-provider \
     --url https://login.microsoftonline.com/{tenant-id}/v2.0 \
     --client-id-list {application-id} \
     --thumbprint-list {thumbprint}
   ```

2. **Create IAM Role**
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Principal": {
           "Federated": "arn:aws:iam::account-id:oidc-provider/login.microsoftonline.com/{tenant-id}/v2.0"
         },
         "Action": "sts:AssumeRoleWithWebIdentity",
         "Condition": {
           "StringEquals": {
             "login.microsoftonline.com/{tenant-id}/v2.0:aud": "{application-id}",
             "login.microsoftonline.com/{tenant-id}/v2.0:sub": "{service-principal-id}"
           }
         }
       }
     ]
   }
   ```

3. **Use in Lambda**
   ```python
   import boto3
   import requests
   
   def get_aws_credentials_from_entra():
       # Get Entra ID token
       entra_token = get_entra_token()
       
       # Exchange for AWS credentials
       sts = boto3.client('sts')
       response = sts.assume_role_with_web_identity(
           RoleArn='arn:aws:iam::account-id:role/EntraFederatedRole',
           RoleSessionName='mcp-gateway-session',
           WebIdentityToken=entra_token
       )
       
       return response['Credentials']
   ```

## Advanced Security Features

### Conditional Access Policies

1. **Create Policy**
   - Azure Portal → **Azure AD** → **Security** → **Conditional Access**
   - **New policy**

2. **Configure Conditions**
   ```
   Name: MCP Gateway Access Policy
   
   Assignments:
   - Users: All users (or specific groups)
   - Cloud apps: MCP OAuth Gateway
   
   Conditions:
   - Sign-in risk: Medium and above → Block
   - Device platforms: All
   - Locations: Exclude trusted locations
   
   Access controls:
   - Grant: Require MFA
   - Session: Sign-in frequency = 1 hour
   ```

### Application Proxy (For On-Premises MCP Servers)

1. **Install Connector**
   - Download and install Application Proxy Connector on-premises
   - Register with your tenant

2. **Configure App**
   ```
   Internal URL: http://internal-mcp-server:8080
   External URL: https://mcp-gateway.yourdomain.com
   Pre-authentication: Azure Active Directory
   ```

### Identity Protection

1. **Risk Policies**
   ```
   User risk policy:
   - High risk → Require password change
   - Medium risk → Require MFA
   
   Sign-in risk policy:
   - High risk → Block access
   - Medium risk → Require MFA
   ```

2. **Risk Detections**
   - Monitor for anonymous IP addresses
   - Atypical travel
   - Malware-linked IP addresses
   - Leaked credentials

## Testing and Validation

### Test OAuth Flow

1. **Authorization Request**
   ```bash
   # Get authorization code
   AUTH_URL="https://login.microsoftonline.com/{tenant-id}/oauth2/v2.0/authorize"
   
   curl -X GET "$AUTH_URL" \
     -G \
     --data-urlencode "client_id={application-id}" \
     --data-urlencode "response_type=code" \
     --data-urlencode "redirect_uri=https://your-gateway.com/oauth/callback" \
     --data-urlencode "scope=openid profile email" \
     --data-urlencode "state=12345" \
     --data-urlencode "code_challenge={challenge}" \
     --data-urlencode "code_challenge_method=S256"
   ```

2. **Token Exchange**
   ```bash
   TOKEN_URL="https://login.microsoftonline.com/{tenant-id}/oauth2/v2.0/token"
   
   curl -X POST "$TOKEN_URL" \
     -H "Content-Type: application/x-www-form-urlencoded" \
     -d "client_id={application-id}" \
     -d "client_secret={secret}" \
     -d "grant_type=authorization_code" \
     -d "code={auth-code}" \
     -d "redirect_uri=https://your-gateway.com/oauth/callback" \
     -d "code_verifier={verifier}"
   ```

3. **Validate Token**
   ```python
   import jwt
   import requests
   
   # Get signing keys
   keys_url = f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys"
   keys = requests.get(keys_url).json()
   
   # Decode and validate
   decoded = jwt.decode(
       token,
       keys,
       algorithms=['RS256'],
       audience=application_id,
       issuer=f"https://login.microsoftonline.com/{tenant_id}/v2.0"
   )
   ```

### Test with Microsoft Graph

```python
import requests

def test_graph_api(access_token):
    """Test Microsoft Graph API access"""
    
    headers = {
        'Authorization': f'Bearer {access_token}',
        'Content-Type': 'application/json'
    }
    
    # Get user profile
    response = requests.get(
        'https://graph.microsoft.com/v1.0/me',
        headers=headers
    )
    
    print(f"User: {response.json()}")
    
    # Get user groups
    response = requests.get(
        'https://graph.microsoft.com/v1.0/me/memberOf',
        headers=headers
    )
    
    print(f"Groups: {response.json()}")
```

## Troubleshooting

### Common Issues

#### 1. AADSTS50011: Reply URL Mismatch
**Solution**: Ensure redirect URI in request exactly matches registered URI (including trailing slashes)

#### 2. AADSTS700016: Invalid Client ID or Secret
**Solution**: 
- Verify client ID is correct
- Regenerate client secret if expired
- Check secret hasn't been truncated

#### 3. AADSTS65001: User Consent Required
**Solution**: 
- Grant admin consent for the application
- Or enable user consent in Azure AD settings

#### 4. AADSTS50146: Missing MFA
**Solution**: 
- User needs to complete MFA registration
- Check Conditional Access policies

#### 5. Token Validation Failures
**Solution**:
```python
# Common validation issues
try:
    decoded = jwt.decode(token, options={"verify_signature": False})
    print(f"Token claims: {decoded}")
    
    # Check these fields
    assert decoded['aud'] == application_id  # Audience
    assert decoded['iss'] == f"https://login.microsoftonline.com/{tenant_id}/v2.0"  # Issuer
    assert decoded['exp'] > time.time()  # Not expired
    
except Exception as e:
    print(f"Validation error: {e}")
```

### Enable Diagnostic Logs

1. **Azure AD Sign-in Logs**
   - Azure Portal → Azure AD → Sign-in logs
   - Filter by application name
   - Check for error codes and details

2. **Audit Logs**
   - Azure Portal → Azure AD → Audit logs
   - Track app registration changes
   - Monitor permission grants

3. **Export to AWS CloudWatch**
   ```python
   # Stream Azure AD logs to CloudWatch
   import boto3
   from azure.monitor.query import LogsQueryClient
   
   def stream_azure_logs_to_cloudwatch():
       # Query Azure logs
       azure_client = LogsQueryClient(credential)
       query = "SigninLogs | where AppDisplayName == 'MCP OAuth Gateway'"
       
       # Send to CloudWatch
       cloudwatch = boto3.client('logs')
       for log in azure_logs:
           cloudwatch.put_log_events(
               logGroupName='/aws/lambda/mcp-auth-gateway',
               logStreamName='azure-ad-signin',
               logEvents=[{
                   'timestamp': log['timestamp'],
                   'message': json.dumps(log)
               }]
           )
   ```

## Best Practices

1. **Security**
   - Use certificate authentication for production
   - Enable Conditional Access policies
   - Implement risk-based authentication
   - Regular secret rotation (every 90 days)

2. **Performance**
   - Cache signing keys (refresh every 24 hours)
   - Implement token caching
   - Use refresh tokens appropriately

3. **Monitoring**
   - Set up alerts for failed sign-ins
   - Monitor token lifetime and refresh patterns
   - Track API permission usage

4. **Compliance**
   - Regular access reviews
   - Audit log retention (minimum 90 days)
   - Document data flow and storage

## Additional Resources

- [Microsoft identity platform documentation](https://docs.microsoft.com/en-us/azure/active-directory/develop/)
- [OAuth 2.0 and OpenID Connect protocols](https://docs.microsoft.com/en-us/azure/active-directory/develop/v2-protocols)
- [Microsoft Graph API reference](https://docs.microsoft.com/en-us/graph/api/overview)
- [Azure AD B2B collaboration](https://docs.microsoft.com/en-us/azure/active-directory/external-identities/)
- [Conditional Access documentation](https://docs.microsoft.com/en-us/azure/active-directory/conditional-access/)