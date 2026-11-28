import base64
import hashlib
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..config import settings

_PREFIX = "enc:v1:"


def _key() -> bytes:
    material = settings.bbb_encryption_key.strip() or f"{settings.jwt_secret_key}::socra-bbb-secrets-v1"
    if len(material) < 16:
        raise ValueError("BBB_ENCRYPTION_KEY doit contenir au moins 16 caractères.")
    return hashlib.sha256(material.encode("utf-8")).digest()


def encrypt_secret(value: str) -> str:
    nonce = secrets.token_bytes(12)
    cipher = AESGCM(_key()).encrypt(nonce, value.encode("utf-8"), b"socra:bbb-secret:v1")
    return _PREFIX + base64.urlsafe_b64encode(nonce + cipher).decode("ascii")


def decrypt_secret(value: str) -> str:
    # Legacy plaintext values remain readable during migration; all new writes
    # are encrypted. Once legacy rows are re-saved, plaintext can be retired.
    if not value or not value.startswith(_PREFIX):
        return value
    try:
        packed = base64.urlsafe_b64decode(value[len(_PREFIX):].encode("ascii"))
        nonce, cipher = packed[:12], packed[12:]
        return AESGCM(_key()).decrypt(nonce, cipher, b"socra:bbb-secret:v1").decode("utf-8")
    except Exception as exc:
        raise ValueError("Impossible de déchiffrer le mot de passe BigBlueButton. Vérifie BBB_ENCRYPTION_KEY.") from exc
