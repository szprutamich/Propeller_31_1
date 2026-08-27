"""
Shared FastAPI dependencies: DB session, API-key auth (gateway), JWT auth (config/admin/analytics),
role guards. Per docs/LLM_Gateway_API_Contract_V1.0.md §2 and Security Annex §2.
"""
from datetime import datetime, timezone

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.security import decode_jwt, hash_api_key
from app.db.session import get_db
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.common import GatewayError


def _aware(dt: datetime | None) -> datetime | None:
    """SQLite drops tzinfo on round-trip; normalise naive datetimes to UTC before comparing."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise GatewayError(401, "missing_credentials", "No Authorization header provided")
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise GatewayError(401, "missing_credentials", "Authorization header must be 'Bearer {token}'")
    return parts[1]


def get_current_gateway_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    """API-key auth for /v1/chat/completions and /v1/queue/* (Contract §2)."""
    token = _bearer_token(authorization)
    key_hash = hash_api_key(token)
    repo = UserRepository(db)

    user = repo.get_by_api_key_hash(key_hash)
    if user is not None:
        if user.api_key_revoked_at is not None:
            raise GatewayError(401, "api_key_revoked", "API key has been revoked")
        if _aware(user.api_key_expires_at) is not None and _aware(user.api_key_expires_at) < datetime.now(timezone.utc):
            raise GatewayError(401, "api_key_expired", "API key has passed its expiry date")
        return user

    # grace-period rotation: previous key still valid until previous_key_revokes_at
    prev_user = repo.get_by_previous_key_hash(key_hash)
    if prev_user is not None and prev_user.previous_key_revokes_at is not None:
        if _aware(prev_user.previous_key_revokes_at) > datetime.now(timezone.utc):
            return prev_user
        raise GatewayError(401, "api_key_revoked", "API key has been revoked")

    raise GatewayError(401, "invalid_api_key", "API key not recognised")


class JwtPrincipal:
    def __init__(self, user_id: str, role: str):
        self.user_id = user_id
        self.role = role


def get_current_principal(authorization: str | None = Header(default=None)) -> JwtPrincipal:
    """JWT auth for /v1/models, /v1/routing, /v1/users, /v1/admin, /v1/analytics, /v1/cache (Contract §2)."""
    token = _bearer_token(authorization)
    try:
        payload = decode_jwt(token)
    except ValueError as exc:
        raise GatewayError(401, "token_expired", str(exc)) from exc
    return JwtPrincipal(user_id=payload.get("sub", ""), role=payload.get("role", "read-only"))


def require_role(*allowed_roles: str):
    def _dep(principal: JwtPrincipal = Depends(get_current_principal)) -> JwtPrincipal:
        if principal.role not in allowed_roles:
            raise GatewayError(403, "forbidden", f"Role '{principal.role}' may not perform this operation")
        return principal

    return _dep


def get_admin(principal: JwtPrincipal = Depends(require_role("admin"))) -> JwtPrincipal:
    return principal


def get_admin_or_readonly(
    principal: JwtPrincipal = Depends(require_role("admin", "read-only")),
) -> JwtPrincipal:
    return principal


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None
