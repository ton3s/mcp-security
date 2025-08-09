import json
import os
import sys
from typing import Dict, Any, Tuple

sys.path.append('/opt/python')
from auth_utils import AuthUtils

auth_utils = AuthUtils()

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Token validation middleware Lambda.
    This function validates bearer tokens and can be used as an authorizer for API Gateway.
    """
    
    try:
        # Extract token from event (supports both direct invocation and API Gateway authorizer format)
        token = None
        
        # API Gateway authorizer format
        if 'authorizationToken' in event:
            auth_header = event['authorizationToken']
            if auth_header.startswith('Bearer '):
                token = auth_header[7:]
        # Direct invocation with headers
        elif 'headers' in event:
            headers = event['headers']
            auth_header = headers.get('authorization', headers.get('Authorization', ''))
            if auth_header.startswith('Bearer '):
                token = auth_header[7:]
        
        if not token:
            # Return unauthorized for API Gateway authorizer
            if 'methodArn' in event:
                return generate_policy('user', 'Deny', event['methodArn'])
            
            # Return 401 for direct invocation
            return {
                'statusCode': 401,
                'body': json.dumps({
                    'error': 'unauthorized',
                    'error_description': 'Missing or invalid authorization header'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'WWW-Authenticate': auth_utils.create_www_authenticate_header(
                        os.environ.get('API_GATEWAY_URL', 'api.example.com'),
                        'invalid_token'
                    )
                }
            }
        
        # Verify the JWT token
        claims = auth_utils.verify_jwt_token(token)
        
        if not claims:
            # Token is invalid or expired
            if 'methodArn' in event:
                return generate_policy('user', 'Deny', event['methodArn'])
            
            return {
                'statusCode': 401,
                'body': json.dumps({
                    'error': 'invalid_token',
                    'error_description': 'The access token is invalid or expired'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'WWW-Authenticate': auth_utils.create_www_authenticate_header(
                        os.environ.get('API_GATEWAY_URL', 'api.example.com'),
                        'invalid_token'
                    )
                }
            }
        
        # Check resource parameter if provided
        if 'queryStringParameters' in event:
            requested_resource = event.get('queryStringParameters', {}).get('resource', '')
            token_resource = claims.get('resource', '')
            
            if requested_resource and token_resource and requested_resource != token_resource:
                if 'methodArn' in event:
                    return generate_policy('user', 'Deny', event['methodArn'])
                
                return {
                    'statusCode': 403,
                    'body': json.dumps({
                        'error': 'insufficient_scope',
                        'error_description': 'Token not valid for requested resource'
                    }),
                    'headers': {
                        'Content-Type': 'application/json',
                        'WWW-Authenticate': auth_utils.create_www_authenticate_header(
                            os.environ.get('API_GATEWAY_URL', 'api.example.com'),
                            'insufficient_scope'
                        )
                    }
                }
        
        # Token is valid
        if 'methodArn' in event:
            # Return policy for API Gateway authorizer
            policy = generate_policy(claims.get('sub', 'user'), 'Allow', event['methodArn'])
            
            # Add claims to context
            policy['context'] = {
                'client_id': claims.get('client_id', ''),
                'scope': claims.get('scope', ''),
                'resource': claims.get('resource', ''),
                'session_id': claims.get('session_id', ''),
                'sub': claims.get('sub', '')
            }
            
            return policy
        
        # Return success for direct invocation
        return {
            'statusCode': 200,
            'body': json.dumps({
                'valid': True,
                'claims': claims
            }),
            'headers': {
                'Content-Type': 'application/json'
            }
        }
        
    except Exception as e:
        print(f"Error in validate handler: {str(e)}")
        
        if 'methodArn' in event:
            return generate_policy('user', 'Deny', event['methodArn'])
        
        return {
            'statusCode': 500,
            'body': json.dumps({
                'error': 'server_error',
                'error_description': 'An internal error occurred'
            }),
            'headers': {
                'Content-Type': 'application/json'
            }
        }


def generate_policy(principal_id: str, effect: str, resource: str) -> Dict[str, Any]:
    """Generate IAM policy for API Gateway authorizer"""
    
    auth_response = {
        'principalId': principal_id
    }
    
    if effect and resource:
        policy_document = {
            'Version': '2012-10-17',
            'Statement': [
                {
                    'Action': 'execute-api:Invoke',
                    'Effect': effect,
                    'Resource': resource
                }
            ]
        }
        auth_response['policyDocument'] = policy_document
    
    return auth_response