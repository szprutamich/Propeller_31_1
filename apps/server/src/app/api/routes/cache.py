"""GET /v1/cache/stats, DELETE /v1/cache (docs/LLM_Gateway_API_Contract_V1.0.md §8)."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.dependencies import JwtPrincipal, get_admin, get_admin_or_readonly
from app.db.session import get_db
from app.services.audit_service import record_audit_event
from app.services.semantic_cache import semantic_cache

router = APIRouter()


class CacheInvalidateRequest(BaseModel):
    invalidation_type: str
    pattern: str | None = None
    entry_id: str | None = None
    reason: str | None = None


@router.get("/cache/stats")
def cache_stats(_principal: JwtPrincipal = Depends(get_admin_or_readonly)):
    return {**semantic_cache.stats(), "window": "all_time"}


@router.delete("/cache")
def invalidate_cache(
    body: CacheInvalidateRequest,
    db: Session = Depends(get_db),
    principal: JwtPrincipal = Depends(get_admin),
):
    count = semantic_cache.invalidate(body.invalidation_type, body.pattern, body.entry_id)

    record_audit_event(
        db, event_type="cache_invalidated", actor_user_id=principal.user_id, actor_role=principal.role,
        resource_type="semantic_cache", resource_id=body.entry_id or body.pattern or "all",
        new_value={"invalidation_type": body.invalidation_type, "count": count}, change_reason=body.reason,
    )

    return {
        "invalidated_count": count,
        "invalidation_type": body.invalidation_type,
        "pattern": body.pattern,
        "requested_by": principal.user_id,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
