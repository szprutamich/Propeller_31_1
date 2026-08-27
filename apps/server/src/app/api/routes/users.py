"""
GET/POST /v1/users, PUT /v1/users/{id}/tier, api-key rotate/revoke
(docs/LLM_Gateway_API_Contract_V1.0.md §12).
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import JwtPrincipal, get_admin
from app.core.security import generate_api_key, hash_api_key, key_display_prefix
from app.db.session import get_db
from app.models.user import User
from app.repositories.request_repository import RequestRepository
from app.repositories.user_repository import UserRepository
from app.schemas.common import GatewayError
from app.schemas.users import (
    ApiKeyRevokeResponse,
    ApiKeyRotateRequest,
    ApiKeyRotateResponse,
    QuotaOut,
    TierUpdateRequest,
    TierUpdateResponse,
    UsageTodayOut,
    UserCreateRequest,
    UserCreateResponse,
    UserListResponse,
    UserOut,
)
from app.services.audit_service import record_audit_event

router = APIRouter()


def _usage_today(db: Session, user_id: str) -> tuple[int, int, float]:
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    rows = RequestRepository(db).list_since(since, limit=100000)
    rows = [r for r in rows if r.user_id == user_id]
    requests_count = len(rows)
    tokens = sum(r.total_tokens or 0 for r in rows)
    cost = sum(float(r.cost_usd or 0) for r in rows)
    return requests_count, tokens, cost


def _to_out(db: Session, u: User) -> UserOut:
    requests_count, tokens, cost = _usage_today(db, u.user_id)
    daily_limit = u.quota_daily_limit
    daily_remaining = (daily_limit - requests_count) if daily_limit is not None else None
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return UserOut(
        user_id=u.user_id,
        display_name=u.display_name,
        tier=u.tier,
        status=u.status,
        api_key_prefix=u.api_key_prefix,
        api_key_expires_at=u.api_key_expires_at.isoformat().replace("+00:00", "Z") if u.api_key_expires_at else None,
        quota=QuotaOut(
            daily_limit=daily_limit,
            monthly_limit=u.quota_monthly_limit,
            daily_used=requests_count,
            daily_remaining=daily_remaining,
            daily_reset_at=tomorrow.isoformat().replace("+00:00", "Z"),
        ),
        usage_today=UsageTodayOut(requests=requests_count, tokens=tokens, cost_usd=round(cost, 6)),
        created_at=u.created_at.isoformat().replace("+00:00", "Z"),
        updated_at=u.updated_at.isoformat().replace("+00:00", "Z"),
    )


@router.get("/users", response_model=UserListResponse)
def list_users(
    tier: str | None = Query(default=None),
    status: str = Query(default="active"),
    limit: int = Query(default=50, le=200),
    db: Session = Depends(get_db),
    _principal: JwtPrincipal = Depends(get_admin),
):
    users = UserRepository(db).list_all(tier=tier, status=status)[:limit]
    return UserListResponse(users=[_to_out(db, u) for u in users], total=len(users))


@router.post("/users", response_model=UserCreateResponse, status_code=201)
def create_user(
    body: UserCreateRequest,
    db: Session = Depends(get_db),
    principal: JwtPrincipal = Depends(get_admin),
):
    plaintext_key = generate_api_key(body.tier)
    expires_at = None
    if body.api_key_expires_days:
        expires_at = datetime.now(timezone.utc) + timedelta(days=body.api_key_expires_days)

    user = User(
        display_name=body.display_name,
        contact_email=body.contact_email,
        tier=body.tier,
        api_key_hash=hash_api_key(plaintext_key),
        api_key_prefix=key_display_prefix(plaintext_key),
        api_key_expires_at=expires_at,
    )
    saved = UserRepository(db).save(user)

    record_audit_event(
        db, event_type="user_created", actor_user_id=principal.user_id, actor_role=principal.role,
        resource_type="user", resource_id=saved.user_id, new_value={"tier": body.tier, "display_name": body.display_name},
    )

    return UserCreateResponse(
        user_id=saved.user_id,
        display_name=saved.display_name,
        tier=saved.tier,
        api_key=plaintext_key,
        api_key_prefix=saved.api_key_prefix,
        api_key_expires_at=saved.api_key_expires_at.isoformat().replace("+00:00", "Z") if saved.api_key_expires_at else None,
        created_at=saved.created_at.isoformat().replace("+00:00", "Z"),
    )


@router.put("/users/{user_id}/tier", response_model=TierUpdateResponse)
def update_tier(
    user_id: str,
    body: TierUpdateRequest,
    db: Session = Depends(get_db),
    principal: JwtPrincipal = Depends(get_admin),
):
    repo = UserRepository(db)
    user = repo.get(user_id)
    if user is None:
        raise GatewayError(404, "not_found", f"user_id '{user_id}' does not exist")

    previous_tier = user.tier
    user.tier = body.tier
    user.updated_at = datetime.now(timezone.utc)
    repo.save(user)

    audit_entry = record_audit_event(
        db, event_type="user_tier_changed", actor_user_id=principal.user_id, actor_role=principal.role,
        resource_type="user", resource_id=user_id, previous_value={"tier": previous_tier},
        new_value={"tier": body.tier}, change_reason=body.change_reason,
    )

    return TierUpdateResponse(
        user_id=user_id, previous_tier=previous_tier, new_tier=body.tier,
        effective_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        propagation_lag_seconds=0.0, audit_id=audit_entry.audit_id,
    )


@router.post("/users/{user_id}/api-key/rotate", response_model=ApiKeyRotateResponse)
def rotate_api_key(
    user_id: str,
    body: ApiKeyRotateRequest,
    db: Session = Depends(get_db),
    principal: JwtPrincipal = Depends(get_admin),
):
    repo = UserRepository(db)
    user = repo.get(user_id)
    if user is None:
        raise GatewayError(404, "not_found", f"user_id '{user_id}' does not exist")

    new_key = generate_api_key(user.tier)
    now = datetime.now(timezone.utc)
    grace_revoke_at = now + timedelta(minutes=body.grace_period_minutes)

    user.previous_api_key_hash = user.api_key_hash
    user.previous_key_revokes_at = grace_revoke_at
    user.api_key_hash = hash_api_key(new_key)
    user.api_key_prefix = key_display_prefix(new_key)
    user.api_key_created_at = now
    user.api_key_expires_at = now + timedelta(days=body.new_expires_days) if body.new_expires_days else None
    repo.save(user)

    audit_entry = record_audit_event(
        db, event_type="api_key_rotated", actor_user_id=principal.user_id, actor_role=principal.role,
        resource_type="user", resource_id=user_id, new_value={"api_key_prefix": user.api_key_prefix},
    )

    return ApiKeyRotateResponse(
        user_id=user_id, new_api_key=new_key, new_api_key_prefix=user.api_key_prefix,
        new_api_key_expires_at=user.api_key_expires_at.isoformat().replace("+00:00", "Z") if user.api_key_expires_at else None,
        previous_key_revokes_at=grace_revoke_at.isoformat().replace("+00:00", "Z"), audit_id=audit_entry.audit_id,
    )


@router.delete("/users/{user_id}/api-key", response_model=ApiKeyRevokeResponse)
def revoke_api_key(
    user_id: str,
    db: Session = Depends(get_db),
    principal: JwtPrincipal = Depends(get_admin),
):
    repo = UserRepository(db)
    user = repo.get(user_id)
    if user is None:
        raise GatewayError(404, "not_found", f"user_id '{user_id}' does not exist")

    now = datetime.now(timezone.utc)
    user.api_key_revoked_at = now
    repo.save(user)

    audit_entry = record_audit_event(
        db, event_type="api_key_revoked", actor_user_id=principal.user_id, actor_role=principal.role,
        resource_type="user", resource_id=user_id, new_value={"revoked_at": now.isoformat()},
    )

    return ApiKeyRevokeResponse(user_id=user_id, revoked_at=now.isoformat().replace("+00:00", "Z"), audit_id=audit_entry.audit_id)
