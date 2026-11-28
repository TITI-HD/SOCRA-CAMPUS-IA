import base64
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import User

bearer = HTTPBearer(auto_error=False)
_ITERATIONS = 310_000
_SCRYPT_PARAMS = (2**14, 8, 1)

try:
    import bcrypt
except ImportError:  # Optional compatibility for Campus IA bcrypt-era accounts.
    bcrypt = None


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    """Verify SOCRA PBKDF2 hashes and imported Campus IA scrypt/bcrypt hashes.

    Legacy scrypt parameters are deliberately pinned to Campus IA's published
    settings to prevent untrusted imported hashes from requesting excessive
    CPU/memory. Successful legacy logins are upgraded by the login endpoint.
    """
    try:
        if encoded.startswith("pbkdf2_sha256$"):
            algorithm, iterations, salt_hex, digest_hex = encoded.split("$", 3)
            if algorithm != "pbkdf2_sha256":
                return False
            rounds = int(iterations)
            if not 100_000 <= rounds <= 1_000_000:
                return False
            digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), rounds)
            return hmac.compare_digest(digest.hex(), digest_hex)

        if encoded.startswith("scrypt$"):
            algorithm, n_text, r_text, p_text, salt_text, digest_text = encoded.split("$", 5)
            n, r, p = int(n_text), int(r_text), int(p_text)
            if algorithm != "scrypt" or (n, r, p) != _SCRYPT_PARAMS:
                return False
            def decode(value: str) -> bytes:
                return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
            salt, expected = decode(salt_text), decode(digest_text)
            if len(salt) != 16 or len(expected) != 32:
                return False
            actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)
            return hmac.compare_digest(actual, expected)

        if encoded.startswith(("$2a$", "$2b$", "$2y$")):
            return bool(bcrypt and bcrypt.checkpw(password.encode("utf-8"), encoded.encode("utf-8")))
        return False
    except (ValueError, TypeError, OverflowError, MemoryError):
        return False


def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": user.id, "role": user.role, "iat": now, "exp": now + timedelta(minutes=settings.jwt_expire_minutes)}
    return jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    # Browser sessions use an HttpOnly cookie. Bearer remains supported for
    # API clients and automated integrations.
    token = credentials.credentials if credentials else request.cookies.get("socra_access_token")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentification requise")
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=["HS256"])
        user_id = payload.get("sub")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Jeton invalide ou expiré")
    user = db.get(User, user_id) if user_id else None
    if not user or not user.active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Compte inactif ou introuvable")
    return user


def require_roles(*roles: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Droits insuffisants pour cette opération")
        return user
    return dependency
