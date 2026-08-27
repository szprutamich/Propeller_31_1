"""
Auth primitives per docs/LLM_Gateway_Security_Annex_V1.0.md §1-2.

- API keys: SHA-256 hashed at rest (DC-003); plaintext returned once at creation.
- JWT: role claims `user | admin | read-only`. POC uses HS256 with a local secret;
  production upgrade path is RS256 with the private key in AWS Secrets Manager
  (see docs/architecture/gap-analysis.md §3).
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from jose import jwt, JWTError

from app.core.config import settings

API_KEY_PREFIX_BY_TIER = {
    "free": "llmgw_fr_",
    "basic": "llmgw_bs_",
    "pro": "llmgw_pr_",
    "enterprise": "llmgw_en_",
}


def generate_api_key(tier: str) -> str:
    prefix = API_KEY_PREFIX_BY_TIER.get(tier, "llmgw_fr_")
    token = secrets.token_hex(16)
    return f"{prefix}{token}"


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def key_display_prefix(api_key: str) -> str:
    """First 12 chars for display/correlation, plus masked tail (DC-003)."""
    return f"{api_key[:12]}****{api_key[-4:]}"


def create_jwt(user_id: str, role: str) -> tuple[str, datetime]:
    ttl_hours = settings.JWT_ADMIN_TTL_HOURS if role == "admin" else settings.JWT_READONLY_TTL_HOURS
    expire = datetime.now(timezone.utc) + timedelta(hours=ttl_hours)
    payload = {"sub": user_id, "role": role, "exp": expire, "iat": datetime.now(timezone.utc)}
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, expire


def decode_jwt(token: str) -> dict:
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError as exc:
        raise ValueError(str(exc)) from exc
