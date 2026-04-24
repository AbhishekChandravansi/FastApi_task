"""
Field-level encryption for sensitive customer data (name, DOB, mobile).
Uses Fernet symmetric encryption — key must be stored in environment, never hardcoded.
Encrypted values are stored as base64 strings prefixed with 'enc:' for easy identification.
"""
import base64
import logging
from cryptography.fernet import Fernet, InvalidToken
from app.core.config import settings

logger = logging.getLogger(__name__)

# Initialise Fernet cipher from env key
try:
    _fernet = Fernet(settings.FIELD_ENCRYPTION_KEY.encode())
except Exception:
    # Fallback for test environments — generate ephemeral key
    _fernet = Fernet(Fernet.generate_key())
    logger.warning("FIELD_ENCRYPTION_KEY not set or invalid — using ephemeral key (data will not persist across restarts)")

PREFIX = "enc:"


def encrypt_field(value: str) -> str:
    """Encrypt a plaintext string. Returns PREFIX + base64(ciphertext)."""
    if not value:
        return value
    token = _fernet.encrypt(value.encode())
    return PREFIX + base64.urlsafe_b64encode(token).decode()


def decrypt_field(value: str) -> str:
    """Decrypt an encrypted field value. Returns plaintext."""
    if not value or not value.startswith(PREFIX):
        return value  # already plaintext or empty
    try:
        token = base64.urlsafe_b64decode(value[len(PREFIX):].encode())
        return _fernet.decrypt(token).decode()
    except (InvalidToken, Exception):
        logger.error("Failed to decrypt field — returning masked placeholder")
        return "***DECRYPTION_ERROR***"


def mask_field(value: str, visible_chars: int = 2) -> str:
    """Return a masked version safe for logs/responses — never logs plaintext."""
    if not value:
        return value
    visible = value[:visible_chars]
    return visible + "*" * max(0, len(value) - visible_chars)
