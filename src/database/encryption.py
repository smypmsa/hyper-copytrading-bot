"""
API key encryption and decryption system.
"""

import os
import base64
import secrets
from typing import Dict, Optional
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import structlog

logger = structlog.get_logger()


class EncryptionError(Exception):
    """Encryption/decryption error"""

    pass


class EncryptionManager:
    """
    Manages API key encryption with user-specific salts and envelope encryption.
    """

    def __init__(self, master_key: Optional[str] = None):
        self.master_key = master_key or os.getenv("ENCRYPTION_KEY")
        if not self.master_key:
            raise EncryptionError("Master encryption key not provided")

        if len(self.master_key.encode()) < 32:
            raise EncryptionError("Master key must be at least 32 bytes")

    def _derive_key(self, user_id: int, salt: bytes) -> bytes:
        """Derive user-specific encryption key from master key and salt"""
        user_data = f"{self.master_key}:{user_id}".encode()

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        return base64.urlsafe_b64encode(kdf.derive(user_data))

    def encrypt_api_key_with_salt(
        self, api_key: str, user_id: int, salt: bytes
    ) -> Dict[str, str]:
        """
        Encrypt API key with user-specific derived key using provided salt.

        Returns:
            Dict containing encrypted_key and salt as base64 strings
        """
        try:
            # Use provided salt
            # Derive user-specific key
            derived_key = self._derive_key(user_id, salt)

            # Encrypt API key
            cipher = Fernet(derived_key)
            encrypted_api_key = cipher.encrypt(api_key.encode())

            # Return base64 encoded values for database storage
            result = {
                "encrypted_key": base64.urlsafe_b64encode(encrypted_api_key).decode(),
                "salt": base64.urlsafe_b64encode(salt).decode(),
            }

            logger.info("API key encrypted successfully", user_id=user_id)
            return result

        except Exception as e:
            logger.error("API key encryption failed", user_id=user_id, error=str(e))
            raise EncryptionError(f"Encryption failed: {str(e)}")

    def encrypt_api_key(self, api_key: str, user_id: int) -> Dict[str, str]:
        """
        Encrypt API key with user-specific derived key using random salt.

        Returns:
            Dict containing encrypted_key and salt as base64 strings
        """
        # Generate random salt for this user
        salt = secrets.token_bytes(16)
        return self.encrypt_api_key_with_salt(api_key, user_id, salt)

    def decrypt_api_key(self, encrypted_data: Dict[str, str], user_id: int) -> str:
        """
        Decrypt API key using user-specific derived key.

        Args:
            encrypted_data: Dict with encrypted_key and salt (base64 strings)
            user_id: User's telegram ID

        Returns:
            Decrypted API key as string
        """
        try:
            # Decode from base64
            encrypted_key = base64.urlsafe_b64decode(encrypted_data["encrypted_key"])
            salt = base64.urlsafe_b64decode(encrypted_data["salt"])

            # Derive the same key used for encryption
            derived_key = self._derive_key(user_id, salt)

            # Decrypt API key
            cipher = Fernet(derived_key)
            decrypted_api_key = cipher.decrypt(encrypted_key).decode()

            logger.debug("API key decrypted successfully", user_id=user_id)
            return decrypted_api_key

        except Exception as e:
            logger.error("API key decryption failed", user_id=user_id, error=str(e))
            raise EncryptionError(f"Decryption failed: {str(e)}")

    def rotate_encryption(
        self, old_encrypted_data: Dict[str, str], user_id: int, new_master_key: str
    ) -> Dict[str, str]:
        """
        Rotate encryption by decrypting with old key and re-encrypting with new key.
        """
        try:
            # Decrypt with current key
            api_key = self.decrypt_api_key(old_encrypted_data, user_id)

            # Create new encryption manager with new master key
            new_manager = EncryptionManager(new_master_key)

            # Re-encrypt with new key
            new_encrypted_data = new_manager.encrypt_api_key(api_key, user_id)

            logger.info("API key encryption rotated", user_id=user_id)
            return new_encrypted_data

        except Exception as e:
            logger.error("Encryption rotation failed", user_id=user_id, error=str(e))
            raise EncryptionError(f"Key rotation failed: {str(e)}")

    @staticmethod
    def generate_master_key() -> str:
        """Generate a secure master key for encryption"""
        return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()

    def validate_api_key_format(self, api_key: str) -> bool:
        """Validate API key format (basic checks)"""
        if not api_key or len(api_key.strip()) < 10:
            return False

        # Add more specific validation based on Hyperliquid API key format
        # This is a placeholder - adjust based on actual API key format
        return True
