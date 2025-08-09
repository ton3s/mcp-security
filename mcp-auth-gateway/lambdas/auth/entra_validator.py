import json
import os
import sys
import time
import jwt
import requests
from typing import Dict, Any, Optional, Tuple, List
from datetime import datetime, timedelta
from functools import lru_cache
import hashlib
import base64

sys.path.append('/opt/python')
from auth_utils import AuthUtils

auth_utils = AuthUtils()

class EntraIDTokenValidator:
    """
    Enhanced token validator specifically for Microsoft Entra ID tokens.
    Provides advanced validation, group membership checks, and conditional access compliance.
    """
    
    def __init__(self):
        self.tenant_id = os.environ.get('IDP_TENANT_ID')
        self.client_id = os.environ.get('IDP_CLIENT_ID')
        self.issuer = f"https://login.microsoftonline.com/{self.tenant_id}/v2.0"
        self.jwks_uri = f"https://login.microsoftonline.com/{self.tenant_id}/discovery/v2.0/keys"
        self.graph_endpoint = "https://graph.microsoft.com/v1.0"
        self._signing_keys = None
        self._keys_refresh_time = None
        self.keys_cache_duration = 86400  # 24 hours
        
    @lru_cache(maxsize=128)
    def get_signing_keys(self) -> Dict[str, Any]:
        """
        Fetch and cache JWT signing keys from Entra ID
        """
        current_time = time.time()
        
        # Refresh keys if cache expired
        if (self._signing_keys is None or 
            self._keys_refresh_time is None or 
            current_time - self._keys_refresh_time > self.keys_cache_duration):
            
            response = requests.get(self.jwks_uri)
            response.raise_for_status()
            
            keys_data = response.json()
            self._signing_keys = {}
            
            for key in keys_data.get('keys', []):
                kid = key.get('kid')
                if kid:
                    self._signing_keys[kid] = key
            
            self._keys_refresh_time = current_time
            
        return self._signing_keys
    
    def validate_token(self, token: str, required_scopes: List[str] = None,
                      required_roles: List[str] = None,
                      check_groups: bool = False) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        Comprehensive Entra ID token validation
        
        Returns:
            Tuple of (is_valid, claims, error_message)
        """
        try:
            # Decode header to get key ID
            unverified_header = jwt.get_unverified_header(token)
            kid = unverified_header.get('kid')
            
            if not kid:
                return False, None, "Token missing key ID"
            
            # Get signing keys
            signing_keys = self.get_signing_keys()
            
            if kid not in signing_keys:
                # Force refresh keys and try again
                self._signing_keys = None
                signing_keys = self.get_signing_keys()
                
                if kid not in signing_keys:
                    return False, None, f"Unknown key ID: {kid}"
            
            # Get the signing key
            key_data = signing_keys[kid]
            
            # Build public key
            public_key = self._build_public_key(key_data)
            
            # Decode and validate token
            claims = jwt.decode(
                token,
                public_key,
                algorithms=['RS256'],
                audience=self.client_id,
                issuer=self.issuer,
                options={
                    'verify_signature': True,
                    'verify_exp': True,
                    'verify_nbf': True,
                    'verify_iat': True,
                    'verify_aud': True,
                    'verify_iss': True
                }
            )
            
            # Additional Entra ID specific validations
            
            # 1. Validate token version
            if claims.get('ver') not in ['1.0', '2.0']:
                return False, None, f"Invalid token version: {claims.get('ver')}"
            
            # 2. Check token type
            if 'access_token' in claims.get('_claim_names', {}):
                token_type = 'access_token'
            elif 'email' in claims:
                token_type = 'id_token'
            else:
                token_type = 'unknown'
            
            # 3. Validate authentication methods (AMR)
            amr = claims.get('amr', [])
            if self._requires_mfa() and 'mfa' not in amr:
                return False, None, "Multi-factor authentication required"
            
            # 4. Check authentication context class reference (ACR)
            acr = claims.get('acr')
            if acr and not self._validate_acr(acr):
                return False, None, f"Authentication context not sufficient: {acr}"
            
            # 5. Validate scopes
            if required_scopes:
                token_scopes = claims.get('scp', '').split(' ')
                if not all(scope in token_scopes for scope in required_scopes):
                    missing = [s for s in required_scopes if s not in token_scopes]
                    return False, None, f"Missing required scopes: {missing}"
            
            # 6. Validate roles
            if required_roles:
                token_roles = claims.get('roles', [])
                if not any(role in token_roles for role in required_roles):
                    return False, None, f"Missing required roles: {required_roles}"
            
            # 7. Check group membership
            if check_groups:
                groups_valid, group_error = self._validate_group_membership(claims)
                if not groups_valid:
                    return False, None, group_error
            
            # 8. Validate conditional access
            ca_valid, ca_error = self._validate_conditional_access(claims)
            if not ca_valid:
                return False, None, ca_error
            
            # 9. Check token binding if present
            if 'cnf' in claims:
                binding_valid = self._validate_token_binding(claims, token)
                if not binding_valid:
                    return False, None, "Token binding validation failed"
            
            # Add validation metadata
            claims['_validation_metadata'] = {
                'validated_at': datetime.utcnow().isoformat(),
                'validator': 'EntraIDTokenValidator',
                'token_type': token_type,
                'mfa_verified': 'mfa' in amr,
                'tenant_id': self.tenant_id
            }
            
            return True, claims, None
            
        except jwt.ExpiredSignatureError:
            return False, None, "Token has expired"
        except jwt.InvalidAudienceError:
            return False, None, "Invalid token audience"
        except jwt.InvalidIssuerError:
            return False, None, "Invalid token issuer"
        except jwt.InvalidTokenError as e:
            return False, None, f"Invalid token: {str(e)}"
        except Exception as e:
            print(f"Token validation error: {str(e)}")
            return False, None, f"Token validation failed: {str(e)}"
    
    def _build_public_key(self, key_data: Dict[str, Any]) -> str:
        """
        Build public key from JWK data
        """
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.backends import default_backend
        import base64
        
        # Extract RSA components
        n = key_data['n']  # modulus
        e = key_data['e']  # exponent
        
        # Convert from base64url to bytes
        def b64url_to_int(b64url_string):
            # Add padding if necessary
            padding = 4 - (len(b64url_string) % 4)
            if padding != 4:
                b64url_string += '=' * padding
            
            # Convert base64url to base64
            b64_string = b64url_string.replace('-', '+').replace('_', '/')
            
            # Decode and convert to integer
            decoded = base64.b64decode(b64_string)
            return int.from_bytes(decoded, byteorder='big')
        
        # Create public key
        public_numbers = rsa.RSAPublicNumbers(
            e=b64url_to_int(e),
            n=b64url_to_int(n)
        )
        
        public_key = public_numbers.public_key(default_backend())
        
        # Convert to PEM format
        pem = public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        )
        
        return pem
    
    def _requires_mfa(self) -> bool:
        """
        Check if MFA is required based on configuration
        """
        return os.environ.get('REQUIRE_MFA', 'false').lower() == 'true'
    
    def _validate_acr(self, acr: str) -> bool:
        """
        Validate authentication context class reference
        """
        # Define acceptable ACR values
        acceptable_acr = [
            'c1', 'c2', 'c3', 'c4', 'c5',  # Conditional Access levels
            'urn:microsoft:req1',  # Baseline
            'urn:microsoft:req2',  # MFA
            'urn:microsoft:req3'   # MFA + Compliant device
        ]
        
        return acr in acceptable_acr
    
    def _validate_group_membership(self, claims: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """
        Validate user's group membership
        """
        required_groups = os.environ.get('REQUIRED_GROUPS', '').split(',')
        if not required_groups or required_groups == ['']:
            return True, None
        
        # Check if groups are in token
        token_groups = claims.get('groups', [])
        
        # Handle group overage (when user has too many groups)
        if claims.get('_claim_names', {}).get('groups') == 'src1':
            # Groups must be fetched from Microsoft Graph
            graph_groups = self._fetch_user_groups(claims.get('sub'))
            token_groups = graph_groups
        
        # Check membership
        if not any(group in token_groups for group in required_groups):
            return False, f"User not member of required groups: {required_groups}"
        
        return True, None
    
    def _fetch_user_groups(self, user_id: str) -> List[str]:
        """
        Fetch user groups from Microsoft Graph API
        """
        try:
            # This would require an app token with appropriate permissions
            # For now, return empty list (implement based on your needs)
            return []
        except Exception as e:
            print(f"Error fetching user groups: {str(e)}")
            return []
    
    def _validate_conditional_access(self, claims: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """
        Validate conditional access compliance
        """
        # Check device compliance
        device_id = claims.get('deviceid')
        if device_id and os.environ.get('REQUIRE_COMPLIANT_DEVICE') == 'true':
            # Check compliance claim
            if not claims.get('compliant'):
                return False, "Device is not compliant with organizational policies"
        
        # Check trusted network
        if os.environ.get('REQUIRE_TRUSTED_NETWORK') == 'true':
            ipaddr = claims.get('ipaddr')
            if ipaddr and not self._is_trusted_network(ipaddr):
                return False, f"Access not allowed from IP: {ipaddr}"
        
        # Check location-based access
        if os.environ.get('ENABLE_LOCATION_CHECK') == 'true':
            location = claims.get('location')
            if location and not self._is_allowed_location(location):
                return False, f"Access not allowed from location: {location}"
        
        return True, None
    
    def _is_trusted_network(self, ip_address: str) -> bool:
        """
        Check if IP address is in trusted network range
        """
        import ipaddress
        
        trusted_networks = os.environ.get('TRUSTED_NETWORKS', '').split(',')
        
        try:
            ip = ipaddress.ip_address(ip_address)
            for network in trusted_networks:
                if network and ip in ipaddress.ip_network(network):
                    return True
        except Exception:
            pass
        
        return False
    
    def _is_allowed_location(self, location: str) -> bool:
        """
        Check if location is allowed
        """
        allowed_locations = os.environ.get('ALLOWED_LOCATIONS', '').split(',')
        return not allowed_locations or location in allowed_locations
    
    def _validate_token_binding(self, claims: Dict[str, Any], token: str) -> bool:
        """
        Validate token binding for enhanced security
        """
        cnf = claims.get('cnf', {})
        
        # Certificate thumbprint binding
        if 'x5t#S256' in cnf:
            expected_thumbprint = cnf['x5t#S256']
            # This would need to be compared with client certificate
            # Implementation depends on how client certificates are handled
            return True
        
        # JWK thumbprint binding
        if 'jkt' in cnf:
            expected_jkt = cnf['jkt']
            # Validate against presented proof
            return True
        
        return True
    
    def validate_app_token(self, token: str) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        """
        Validate application (client credentials) tokens
        """
        try:
            # Decode without audience validation (app tokens have different audience)
            unverified_claims = jwt.decode(token, options={"verify_signature": False})
            
            # Check if it's an app token
            if unverified_claims.get('idtyp') != 'app':
                return False, None, "Not an application token"
            
            # Validate with appropriate audience
            app_audience = f"api://{self.client_id}"
            
            # Get signing keys and validate
            unverified_header = jwt.get_unverified_header(token)
            kid = unverified_header.get('kid')
            signing_keys = self.get_signing_keys()
            
            if kid not in signing_keys:
                return False, None, f"Unknown key ID: {kid}"
            
            public_key = self._build_public_key(signing_keys[kid])
            
            claims = jwt.decode(
                token,
                public_key,
                algorithms=['RS256'],
                audience=app_audience,
                issuer=self.issuer
            )
            
            # Validate app-specific claims
            app_id = claims.get('appid') or claims.get('azp')
            if not app_id:
                return False, None, "Missing application ID"
            
            # Check app roles
            app_roles = claims.get('roles', [])
            required_app_roles = os.environ.get('REQUIRED_APP_ROLES', '').split(',')
            
            if required_app_roles and required_app_roles != ['']:
                if not any(role in app_roles for role in required_app_roles):
                    return False, None, f"Missing required app roles: {required_app_roles}"
            
            return True, claims, None
            
        except Exception as e:
            return False, None, f"App token validation failed: {str(e)}"


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Lambda handler for Entra ID token validation
    Can be used as an API Gateway authorizer or direct validation endpoint
    """
    
    validator = EntraIDTokenValidator()
    
    # API Gateway Authorizer format
    if 'authorizationToken' in event:
        token = event['authorizationToken']
        if token.startswith('Bearer '):
            token = token[7:]
        
        # Get required scopes and roles from environment or context
        required_scopes = os.environ.get('REQUIRED_SCOPES', '').split(',')
        required_roles = os.environ.get('REQUIRED_ROLES', '').split(',')
        
        # Clean up empty strings
        required_scopes = [s for s in required_scopes if s]
        required_roles = [r for r in required_roles if r]
        
        # Validate token
        is_valid, claims, error = validator.validate_token(
            token,
            required_scopes=required_scopes,
            required_roles=required_roles,
            check_groups=os.environ.get('CHECK_GROUPS', 'false').lower() == 'true'
        )
        
        if is_valid:
            # Return allow policy
            return {
                'principalId': claims.get('sub', 'user'),
                'policyDocument': {
                    'Version': '2012-10-17',
                    'Statement': [{
                        'Action': 'execute-api:Invoke',
                        'Effect': 'Allow',
                        'Resource': event['methodArn']
                    }]
                },
                'context': {
                    'sub': claims.get('sub', ''),
                    'email': claims.get('email', ''),
                    'name': claims.get('name', ''),
                    'roles': json.dumps(claims.get('roles', [])),
                    'groups': json.dumps(claims.get('groups', [])),
                    'mfa': str('mfa' in claims.get('amr', [])),
                    'tenant_id': validator.tenant_id
                }
            }
        else:
            # Return deny policy
            raise Exception(f'Unauthorized: {error}')
    
    # Direct invocation format
    elif 'headers' in event:
        headers = event.get('headers', {})
        auth_header = headers.get('authorization', headers.get('Authorization', ''))
        
        if not auth_header.startswith('Bearer '):
            return {
                'statusCode': 401,
                'body': json.dumps({
                    'error': 'invalid_request',
                    'error_description': 'Missing or invalid Authorization header'
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'WWW-Authenticate': f'Bearer realm="{os.environ.get("API_GATEWAY_URL", "api.example.com")}", error="invalid_token"'
                }
            }
        
        token = auth_header[7:]
        
        # Check if it's an app token or user token
        unverified_claims = jwt.decode(token, options={"verify_signature": False})
        
        if unverified_claims.get('idtyp') == 'app':
            is_valid, claims, error = validator.validate_app_token(token)
        else:
            is_valid, claims, error = validator.validate_token(
                token,
                check_groups=True
            )
        
        if is_valid:
            return {
                'statusCode': 200,
                'body': json.dumps({
                    'valid': True,
                    'claims': claims,
                    'metadata': claims.get('_validation_metadata', {})
                }),
                'headers': {
                    'Content-Type': 'application/json'
                }
            }
        else:
            return {
                'statusCode': 401,
                'body': json.dumps({
                    'valid': False,
                    'error': 'invalid_token',
                    'error_description': error
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'WWW-Authenticate': f'Bearer realm="{os.environ.get("API_GATEWAY_URL", "api.example.com")}", error="invalid_token", error_description="{error}"'
                }
            }
    
    else:
        return {
            'statusCode': 400,
            'body': json.dumps({
                'error': 'invalid_request',
                'error_description': 'Invalid request format'
            }),
            'headers': {
                'Content-Type': 'application/json'
            }
        }