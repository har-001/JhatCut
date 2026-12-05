"""Cryptographic security helpers: password hashing, JWT, token encryption, signed URLs."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Any, Dict, Optional

import bcrypt
from cryptography.fernet import Fernet, InvalidToken
import jwt

from app.core.config import get_settings


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    """Hash a user password securely with bcrypt (pre-hashed SHA-256 to avoid 72-byte truncation)."""
    digest = hashlib.sha256(password.encode("utf-8")).hexdigest().encode("utf-8")
    return bcrypt.hashpw(digest, bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against its stored bcrypt hash."""
    try:
        digest = hashlib.sha256(password.encode("utf-8")).hexdigest().encode("utf-8")
        return bcrypt.checkpw(digest, password_hash.encode("utf-8"))
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    """Return SHA-256 hex digest for storing opaque refresh/reset tokens safely."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_opaque_token(n_bytes: int = 36) -> str:
    """Generate a URL-safe cryptographically secure opaque token."""
    return secrets.token_urlsafe(n_bytes)


def create_access_token(
    user_id: str,
    email: str,
    role: str = "user",
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Issue a signed JWT access token."""
    settings = get_settings()
    now = utcnow()
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    payload: Dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "role": role,
        "type": "access",
        "iss": "clipforge-api",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "jti": secrets.token_hex(12),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def decode_access_token(token: str) -> Dict[str, Any]:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=["HS256"],
        issuer="clipforge-api",
    )
    if payload.get("type") != "access" or not payload.get("sub"):
        raise jwt.InvalidTokenError("Invalid access token payload")
    return payload


def _get_fernet() -> Fernet:
    """Resolve Fernet instance using configured ENCRYPTION_KEY or deterministic dev derivation."""
    settings = get_settings()
    if settings.ENCRYPTION_KEY:
        key_bytes = settings.ENCRYPTION_KEY.encode("utf-8")
        return Fernet(key_bytes)
    # Dev derivation only; production should configure an explicit Fernet ENCRYPTION_KEY.
    derived = base64.urlsafe_b64encode(
        hashlib.sha256(f"fernet::{settings.SECRET_KEY}".encode("utf-8")).digest()
    )
    return Fernet(derived)


def encrypt_secret(plaintext: str) -> str:
    """Encrypt an OAuth token or sensitive string at rest using Fernet."""
    if not plaintext:
        return ""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a stored Fernet-encrypted token."""
    if not ciphertext:
        return ""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt stored credential") from exc


def sign_storage_token(storage_key: str, user_id: str, ttl_seconds: Optional[int] = None) -> str:
    """Create a short-lived HMAC-SHA256 signed token authorizing access to a private storage key."""
    settings = get_settings()
    ttl = ttl_seconds or settings.SIGNED_URL_TTL_SECONDS
    exp = int((utcnow() + timedelta(seconds=ttl)).timestamp())
    payload = f"{storage_key}|{user_id}|{exp}"
    encoded = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii")
    sig = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        encoded.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{encoded}.{sig}"


def verify_storage_token(token: str) -> Optional[Dict[str, Any]]:
    """Verify signed storage URL token integrity and expiration."""
    try:
        encoded, sig = token.split(".", 1)
    except ValueError:
        return None
    settings = get_settings()
    expected_sig = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        encoded.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None
    try:
        decoded = base64.urlsafe_b64decode(encoded.encode("ascii")).decode("utf-8")
        storage_key, user_id, exp_str = decoded.split("|", 2)
        exp = int(exp_str)
    except Exception:
        return None
    if int(utcnow().timestamp()) > exp:
        return None
    return {"storage_key": storage_key, "user_id": user_id, "exp": exp}
