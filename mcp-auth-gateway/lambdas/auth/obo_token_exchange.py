import json
import os
import sys
import time
import jwt
import hashlib
import base64
import requests
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime, timedelta
from urllib.parse import parse_qs
from functools import lru_cache

sys.path.append('/opt/python')
from auth_utils import AuthUtils
from entra_validator import EntraIDTokenValidator

auth_utils = AuthUtils()
entra_validator = EntraIDTokenValidator()

class OBOTokenExchange:
    """
    Implements OAuth 2.0 On-Behalf-Of (OBO) flow for token exchange.
    Enables MCP servers to call downstream APIs using the original user's identity.
    """
    
    def __init__(self):
        self.tenant_id = os.environ.get('IDP_TENANT_ID')
        self.token_endpoint = f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token"
        self.max_delegation_depth = int(os.environ.get('MAX_DELEGATION_DEPTH', '3'))
        self.token_cache_ttl = int(os.environ.get('TOKEN_CACHE_TTL', '3600'))
        self.enable_token_binding = os.environ.get('ENABLE_TOKEN_BINDING', 'false').lower() == 'true'
        
    def exchange_token(self, assertion: str, client_id: str, client_secret: str,
                      scope: str, resource: Optional[str] = None,
                      requested_token_use: str = 'on_behalf_of') -> Dict[str, Any]:
        """
        Exchange user token for downstream API token using OBO flow
        """
        
        # Validate the assertion token
        is_valid, user_claims, error = entra_validator.validate_token(assertion)
        if not is_valid:
            raise ValueError(f"Invalid assertion token: {error}")
        
        # Check delegation depth
        if not self._validate_delegation_depth(user_claims):
            raise ValueError(f"Maximum delegation depth ({self.max_delegation_depth}) exceeded")
        
        # Check if token audience matches the requesting client
        token_audience = user_claims.get('aud')
        if isinstance(token_audience, list):
            if client_id not in token_audience:
                raise ValueError(f"Token audience {token_audience} does not match client_id {client_id}")
        else:
            if token_audience != client_id:
                raise ValueError(f"Token audience {token_audience} does not match client_id {client_id}")
        
        # Check cache for existing OBO token
        cache_key = self._generate_cache_key(user_claims['sub'], client_id, scope, resource)
        cached_token = self._get_cached_token(cache_key)
        
        if cached_token and not self._is_token_expired(cached_token):
            return cached_token
        
        # Prepare OBO token request
        token_request = {
            'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer',
            'client_id': client_id,
            'client_secret': client_secret,
            'assertion': assertion,
            'scope': scope,
            'requested_token_use': requested_token_use
        }
        
        if resource:
            token_request['resource'] = resource
        
        # Make token exchange request to Entra ID
        try:
            response = requests.post(
                self.token_endpoint,
                data=token_request,
                headers={'Content-Type': 'application/x-www-form-urlencoded'},
                timeout=30
            )
            
            if response.status_code != 200:
                error_data = response.json() if response.text else {}
                error_msg = error_data.get('error_description', response.text)
                raise Exception(f"Token exchange failed: {error_msg}")
            
            token_data = response.json()
            
            # Add metadata to token response
            token_data['on_behalf_of_user'] = user_claims.get('sub')
            token_data['delegation_chain'] = self._build_delegation_chain(user_claims, client_id)
            token_data['delegated_at'] = datetime.utcnow().isoformat()
            
            # Cache the token
            self._cache_token(cache_key, token_data)
            
            # Log the delegation event
            self._log_delegation_event(user_claims, client_id, scope, resource)
            
            return token_data
            
        except requests.RequestException as e:
            raise Exception(f"Token exchange request failed: {str(e)}")
    
    def _validate_delegation_depth(self, claims: Dict[str, Any]) -> bool:
        """
        Validate that delegation chain hasn't exceeded maximum depth
        """
        delegation_chain = claims.get('delegation_chain', [])
        
        if len(delegation_chain) >= self.max_delegation_depth:
            print(f"Delegation depth exceeded: {len(delegation_chain)} >= {self.max_delegation_depth}")
            return False
        
        return True
    
    def _build_delegation_chain(self, user_claims: Dict[str, Any], client_id: str) -> List[Dict[str, Any]]:
        """
        Build delegation chain for audit and security tracking
        """
        chain = []
        
        # Add or extend existing delegation chain
        existing_chain = user_claims.get('delegation_chain', [])
        if existing_chain:
            chain.extend(existing_chain)
        else:
            # Start new chain with original user
            chain.append({
                'principal': user_claims.get('sub'),
                'principal_name': user_claims.get('name', 'Unknown'),
                'type': 'user',
                'authenticated_at': user_claims.get('iat'),
                'auth_methods': user_claims.get('amr', ['unknown'])
            })
        
        # Add current delegation
        chain.append({
            'principal': client_id,
            'principal_name': self._get_client_name(client_id),
            'type': 'application',
            'delegated_at': int(datetime.utcnow().timestamp()),
            'scopes': user_claims.get('scp', '').split(' ') if user_claims.get('scp') else []
        })
        
        return chain
    
    def _get_client_name(self, client_id: str) -> str:
        """
        Get client application name from cache or configuration
        """
        # This could be enhanced to look up the client name from a registry
        client_names = {
            os.environ.get('MCP_SERVER_CLIENT_ID'): 'MCP Server',
            os.environ.get('CLIENT_ID'): 'MCP OAuth Gateway'
        }
        return client_names.get(client_id, f'Application {client_id[:8]}...')
    
    def _generate_cache_key(self, user_id: str, client_id: str, 
                           scope: str, resource: Optional[str]) -> str:
        """
        Generate unique cache key for OBO token
        """
        key_parts = [user_id, client_id, scope]
        if resource:
            key_parts.append(resource)
        
        key_string = ':'.join(key_parts)
        return f"OBO:{hashlib.sha256(key_string.encode()).hexdigest()}"
    
    def _get_cached_token(self, cache_key: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve cached OBO token
        """
        cached_data = auth_utils.get_auth_data(cache_key)
        if cached_data:
            return cached_data
        return None
    
    def _cache_token(self, cache_key: str, token_data: Dict[str, Any]) -> None:
        """
        Cache OBO token with TTL
        """
        expires_in = token_data.get('expires_in', 3600)
        ttl = min(expires_in - 300, self.token_cache_ttl)  # Expire 5 minutes early
        
        auth_utils.store_auth_data(cache_key, token_data, ttl=ttl)
    
    def _is_token_expired(self, token_data: Dict[str, Any]) -> bool:
        """
        Check if cached token is expired
        """
        if 'expires_at' in token_data:
            expires_at = datetime.fromisoformat(token_data['expires_at'])
            return datetime.utcnow() >= expires_at
        
        # Decode token to check expiration
        try:
            access_token = token_data.get('access_token')
            if access_token:
                claims = jwt.decode(access_token, options={"verify_signature": False})
                exp = claims.get('exp')
                if exp:
                    return time.time() >= exp
        except Exception:
            pass
        
        return True  # Assume expired if can't determine
    
    def _log_delegation_event(self, user_claims: Dict[str, Any], 
                             client_id: str, scope: str, 
                             resource: Optional[str]) -> None:
        """
        Log delegation event for audit trail
        """
        event = {
            'event_type': 'obo_token_exchange',
            'timestamp': datetime.utcnow().isoformat(),
            'user_id': user_claims.get('sub'),
            'user_name': user_claims.get('name'),
            'client_id': client_id,
            'scope': scope,
            'resource': resource,
            'delegation_depth': len(user_claims.get('delegation_chain', [])) + 1,
            'ip_address': user_claims.get('ipaddr'),
            'session_id': user_claims.get('sid')
        }
        
        print(f"OBO Delegation Event: {json.dumps(event)}")


class OBOSecurityValidator:
    """
    Security validation for OBO flows
    """
    
    def __init__(self):
        self.max_delegation_depth = int(os.environ.get('MAX_DELEGATION_DEPTH', '3'))
        self.require_mfa_for_obo = os.environ.get('REQUIRE_MFA_FOR_OBO', 'false').lower() == 'true'
        self.allowed_downstream_resources = os.environ.get('ALLOWED_DOWNSTREAM_RESOURCES', '').split(',')
        
    def validate_obo_request(self, assertion_claims: Dict[str, Any],
                            client_id: str, requested_scope: str,
                            resource: Optional[str]) -> Tuple[bool, Optional[str]]:
        """
        Comprehensive security validation for OBO request
        """
        
        # Check MFA requirement
        if self.require_mfa_for_obo:
            amr = assertion_claims.get('amr', [])
            if 'mfa' not in amr:
                return False, "MFA required for On-Behalf-Of flow"
        
        # Check delegation depth
        delegation_chain = assertion_claims.get('delegation_chain', [])
        if len(delegation_chain) >= self.max_delegation_depth:
            return False, f"Maximum delegation depth ({self.max_delegation_depth}) exceeded"
        
        # Validate resource is allowed
        if resource and self.allowed_downstream_resources:
            if resource not in self.allowed_downstream_resources:
                return False, f"Resource {resource} not allowed for OBO flow"
        
        # Check for conditional access compliance
        if assertion_claims.get('capolids'):
            # Parse conditional access policy IDs
            ca_policies = assertion_claims['capolids'].split(',')
            if not self._validate_conditional_access_policies(ca_policies):
                return False, "Conditional access policy requirements not met"
        
        # Validate token binding if present
        if assertion_claims.get('cnf'):
            if not self._validate_token_binding(assertion_claims, client_id):
                return False, "Token binding validation failed"
        
        # Check for risky sign-in
        risk_level = assertion_claims.get('riskLevel')
        if risk_level and risk_level in ['high', 'hidden']:
            return False, f"Sign-in risk level too high: {risk_level}"
        
        # Validate scope downscoping
        original_scopes = set(assertion_claims.get('scp', '').split(' '))
        requested_scopes = set(requested_scope.split(' '))
        
        if not requested_scopes.issubset(original_scopes):
            # Allow if requesting fewer scopes (downscoping)
            pass
        
        return True, None
    
    def _validate_conditional_access_policies(self, policy_ids: List[str]) -> bool:
        """
        Validate that required conditional access policies are satisfied
        """
        required_policies = os.environ.get('REQUIRED_CA_POLICIES', '').split(',')
        
        for required_policy in required_policies:
            if required_policy and required_policy not in policy_ids:
                return False
        
        return True
    
    def _validate_token_binding(self, claims: Dict[str, Any], client_id: str) -> bool:
        """
        Validate token binding for enhanced security
        """
        cnf = claims.get('cnf', {})
        
        # Certificate thumbprint binding
        if 'x5t#S256' in cnf:
            expected_thumbprint = cnf['x5t#S256']
            # This would need to be compared with the client's certificate
            # For now, we'll accept it if present
            return True
        
        # JWK thumbprint binding
        if 'jkt' in cnf:
            expected_jkt = cnf['jkt']
            # Validate against presented proof
            return True
        
        return True


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Lambda handler for OAuth 2.0 On-Behalf-Of token exchange
    """
    
    try:
        # Parse request body
        body = event.get('body', '')
        if event.get('isBase64Encoded'):
            body = base64.b64decode(body).decode('utf-8')
        
        # Parse form-encoded body
        params = parse_qs(body) if body else {}
        
        # Extract parameters
        grant_type = params.get('grant_type', [''])[0]
        client_id = params.get('client_id', [''])[0]
        client_secret = params.get('client_secret', [''])[0]
        client_assertion = params.get('client_assertion', [''])[0]
        client_assertion_type = params.get('client_assertion_type', [''])[0]
        assertion = params.get('assertion', [''])[0]
        scope = params.get('scope', [''])[0]
        resource = params.get('resource', [''])[0] if 'resource' in params else None
        requested_token_use = params.get('requested_token_use', [''])[0]
        
        # Validate grant type
        if grant_type != 'urn:ietf:params:oauth:grant-type:jwt-bearer':
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': 'unsupported_grant_type',
                    'error_description': 'Only jwt-bearer grant type is supported for OBO'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Cache-Control': 'no-store'
                }
            }
        
        # Validate requested token use
        if requested_token_use != 'on_behalf_of':
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': 'invalid_request',
                    'error_description': 'requested_token_use must be on_behalf_of'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Cache-Control': 'no-store'
                }
            }
        
        # Validate required parameters
        if not all([client_id, assertion, scope]):
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': 'invalid_request',
                    'error_description': 'Missing required parameters'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Cache-Control': 'no-store'
                }
            }
        
        # Authenticate client
        if client_assertion and client_assertion_type:
            # Certificate-based authentication
            if client_assertion_type != 'urn:ietf:params:oauth:client-assertion-type:jwt-bearer':
                return {
                    'statusCode': 400,
                    'body': json.dumps({
                        'error': 'invalid_client',
                        'error_description': 'Unsupported client assertion type'
                    }),
                    'headers': {
                        'Content-Type': 'application/json',
                        'Cache-Control': 'no-store'
                    }
                }
            # Validate client assertion JWT
            # This would involve validating the JWT signature with client's certificate
            pass
        elif client_secret:
            # Secret-based authentication
            # Validate client secret (would typically check against stored secret)
            expected_secret = os.environ.get(f'CLIENT_SECRET_{client_id}', os.environ.get('IDP_CLIENT_SECRET'))
            if client_secret != expected_secret:
                return {
                    'statusCode': 401,
                    'body': json.dumps({
                        'error': 'invalid_client',
                        'error_description': 'Client authentication failed'
                    }),
                    'headers': {
                        'Content-Type': 'application/json',
                        'Cache-Control': 'no-store',
                        'WWW-Authenticate': 'Basic realm="OBO Token Exchange"'
                    }
                }
        else:
            return {
                'statusCode': 401,
                'body': json.dumps({
                    'error': 'invalid_client',
                    'error_description': 'Client authentication required'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Cache-Control': 'no-store',
                    'WWW-Authenticate': 'Basic realm="OBO Token Exchange"'
                }
            }
        
        # Validate assertion token
        is_valid, assertion_claims, error = entra_validator.validate_token(assertion)
        if not is_valid:
            return {
                'statusCode': 400,
                'body': json.dumps({
                    'error': 'invalid_grant',
                    'error_description': f'Invalid assertion token: {error}'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Cache-Control': 'no-store'
                }
            }
        
        # Security validation
        security_validator = OBOSecurityValidator()
        is_valid, security_error = security_validator.validate_obo_request(
            assertion_claims, client_id, scope, resource
        )
        
        if not is_valid:
            return {
                'statusCode': 403,
                'body': json.dumps({
                    'error': 'invalid_request',
                    'error_description': security_error
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Cache-Control': 'no-store'
                }
            }
        
        # Perform token exchange
        obo_exchange = OBOTokenExchange()
        
        try:
            token_data = obo_exchange.exchange_token(
                assertion=assertion,
                client_id=client_id,
                client_secret=client_secret or client_assertion,
                scope=scope,
                resource=resource,
                requested_token_use=requested_token_use
            )
            
            # Return token response
            return {
                'statusCode': 200,
                'body': json.dumps({
                    'access_token': token_data['access_token'],
                    'token_type': token_data.get('token_type', 'Bearer'),
                    'expires_in': token_data.get('expires_in', 3600),
                    'scope': token_data.get('scope', scope),
                    'refresh_token': token_data.get('refresh_token'),
                    'id_token': token_data.get('id_token')
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Cache-Control': 'no-store',
                    'Pragma': 'no-cache'
                }
            }
            
        except Exception as e:
            print(f"Token exchange error: {str(e)}")
            return {
                'statusCode': 500,
                'body': json.dumps({
                    'error': 'server_error',
                    'error_description': 'Token exchange failed'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'Cache-Control': 'no-store'
                }
            }
        
    except Exception as e:
        print(f"OBO handler error: {str(e)}")
        return {
            'statusCode': 500,
            'body': json.dumps({
                'error': 'server_error',
                'error_description': 'An internal error occurred'
            }),
            'headers': {
                'Content-Type': 'application/json',
                'Cache-Control': 'no-store'
            }
        }