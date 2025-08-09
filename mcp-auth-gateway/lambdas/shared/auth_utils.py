import json
import base64
import hashlib
import hmac
import time
import secrets
from typing import Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
import jwt
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.backends import default_backend
import boto3

dynamodb = boto3.resource('dynamodb')
kms = boto3.client('kms')
secrets_manager = boto3.client('secretsmanager')

class AuthUtils:
    def __init__(self):
        self.table = dynamodb.Table('mcp_auth_store')
        self._encryption_key = None
        self._jwt_secret = None
    
    def get_encryption_key(self) -> bytes:
        if not self._encryption_key:
            response = secrets_manager.get_secret_value(SecretId='mcp-auth-encryption-key')
            self._encryption_key = base64.b64decode(response['SecretString'])
        return self._encryption_key
    
    def get_jwt_secret(self) -> str:
        if not self._jwt_secret:
            response = secrets_manager.get_secret_value(SecretId='mcp-auth-jwt-secret')
            self._jwt_secret = response['SecretString']
        return self._jwt_secret
    
    def generate_code_challenge(self, verifier: str) -> str:
        digest = hashlib.sha256(verifier.encode('utf-8')).digest()
        b64 = base64.urlsafe_b64encode(digest).decode('utf-8')
        return b64.rstrip('=')
    
    def verify_code_challenge(self, verifier: str, challenge: str, method: str = 'S256') -> bool:
        if method == 'plain':
            return verifier == challenge
        elif method.upper() == 'S256':
            computed = self.generate_code_challenge(verifier)
            return computed == challenge
        return False
    
    def generate_state(self) -> str:
        return secrets.token_urlsafe(32)
    
    def generate_code(self) -> str:
        return secrets.token_urlsafe(32)
    
    def encrypt_session(self, session_id: str) -> str:
        key = self.get_encryption_key()
        iv = secrets.token_bytes(16)
        cipher = Cipher(
            algorithms.AES(key),
            modes.CBC(iv),
            backend=default_backend()
        )
        encryptor = cipher.encryptor()
        
        # Pad session_id to AES block size
        block_size = 16
        padded = session_id.encode('utf-8')
        padding_len = block_size - (len(padded) % block_size)
        padded += bytes([padding_len]) * padding_len
        
        encrypted = encryptor.update(padded) + encryptor.finalize()
        return base64.urlsafe_b64encode(iv + encrypted).decode('utf-8')
    
    def decrypt_session(self, encrypted: str) -> str:
        key = self.get_encryption_key()
        data = base64.urlsafe_b64decode(encrypted.encode('utf-8'))
        iv = data[:16]
        ciphertext = data[16:]
        
        cipher = Cipher(
            algorithms.AES(key),
            modes.CBC(iv),
            backend=default_backend()
        )
        decryptor = cipher.decryptor()
        decrypted = decryptor.update(ciphertext) + decryptor.finalize()
        
        # Remove padding
        padding_len = decrypted[-1]
        return decrypted[:-padding_len].decode('utf-8')
    
    def create_jwt_token(self, claims: Dict[str, Any], expires_in: int = 3600) -> str:
        secret = self.get_jwt_secret()
        now = datetime.utcnow()
        payload = {
            'iat': now,
            'exp': now + timedelta(seconds=expires_in),
            'nbf': now,
            **claims
        }
        return jwt.encode(payload, secret, algorithm='HS256')
    
    def verify_jwt_token(self, token: str) -> Optional[Dict[str, Any]]:
        try:
            secret = self.get_jwt_secret()
            return jwt.decode(token, secret, algorithms=['HS256'])
        except jwt.ExpiredSignatureError:
            return None
        except jwt.InvalidTokenError:
            return None
    
    def store_auth_data(self, key: str, data: Dict[str, Any], ttl: int = 3600) -> None:
        self.table.put_item(
            Item={
                'pk': key,
                'data': json.dumps(data),
                'ttl': int(time.time()) + ttl,
                'created_at': datetime.utcnow().isoformat()
            }
        )
    
    def get_auth_data(self, key: str) -> Optional[Dict[str, Any]]:
        try:
            response = self.table.get_item(Key={'pk': key})
            if 'Item' in response:
                return json.loads(response['Item']['data'])
            return None
        except Exception:
            return None
    
    def delete_auth_data(self, key: str) -> None:
        self.table.delete_item(Key={'pk': key})
    
    def validate_bearer_token(self, headers: Dict[str, str]) -> Tuple[bool, Optional[Dict[str, Any]]]:
        auth_header = headers.get('authorization', headers.get('Authorization', ''))
        if not auth_header.startswith('Bearer '):
            return False, None
        
        token = auth_header[7:]
        claims = self.verify_jwt_token(token)
        if not claims:
            return False, None
        
        return True, claims
    
    def create_www_authenticate_header(self, realm: str, error: Optional[str] = None) -> str:
        header = f'Bearer realm="{realm}"'
        if error:
            header += f', error="{error}"'
        return header