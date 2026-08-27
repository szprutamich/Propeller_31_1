"""GET/PUT /v1/routing + /v1/routing/history (docs/LLM_Gateway_API_Contract_V1.0.md §11)."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import JwtPrincipal, get_admin, get_admin_or_readonly
from app.db.session import get_db
from app.models.routing_config import RoutingConfig
from app.repositories.routing_repository import RoutingRepository
from app.schemas.common import GatewayError
from app.schemas.routing import (
    RoutingConfigOut,
    RoutingConfigUpdateRequest,
    RoutingConfigUpdateResponse,
    RoutingHistoryEntry,
    RoutingHistoryResponse,
)
from app.services.audit_service import record_audit_event
from app.services.model_selector import DEFAULT_WEIGHTS

router = APIRouter()


def _default_config() -> dict:
    return {
        "failover_chain": [
            {"level": 1, "description": "Same model, different provider slot", "models": []},
            {"level": 2, "description": "Same model, different region slot", "models": []},
            {"level": 3, "description": "Different model, same family", "models": []},
            {"level": 4, "description": "Different model, different family", "models": []},
        ],
        "nfr_mapping": [],
        "similarity_threshold": 0.85,
        "scoring_weights": DEFAULT_WEIGHTS,
    }


@router.get("/routing", response_model=RoutingConfigOut)
def get_routing(
    db: Session = Depends(get_db),
    _principal: JwtPrincipal = Depends(get_admin_or_readonly),
):
    active = RoutingRepository(db).get_active()
    if active is None:
        defaults = _default_config()
        return RoutingConfigOut(
            failover_chain=defaults["failover_chain"],
            nfr_mapping=defaults["nfr_mapping"],
            similarity_threshold=defaults["similarity_threshold"],
            scoring_weights=defaults["scoring_weights"],
            propagated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        )
    return RoutingConfigOut(
        failover_chain=active.failover_chain,
        nfr_mapping=active.nfr_mapping,
        similarity_threshold=float(active.similarity_threshold),
        scoring_weights=active.scoring_weights,
        propagated_at=(active.activated_at or active.created_at).isoformat().replace("+00:00", "Z"),
    )


@router.put("/routing", response_model=RoutingConfigUpdateResponse)
def update_routing(
    body: RoutingConfigUpdateRequest,
    db: Session = Depends(get_db),
    principal: JwtPrincipal = Depends(get_admin),
):
    repo = RoutingRepository(db)
    previous = repo.get_active()
    previous_value = None
    if previous is not None:
        previous_value = {
            "failover_chain": previous.failover_chain,
            "nfr_mapping": previous.nfr_mapping,
            "similarity_threshold": float(previous.similarity_threshold),
            "scoring_weights": previous.scoring_weights,
        }
        previous.deactivated_at = datetime.now(timezone.utc)
    repo.deactivate_all()

    new_version = repo.latest_version() + 1
    now = datetime.now(timezone.utc)
    config = RoutingConfig(
        version=new_version,
        is_active=True,
        failover_chain=[level.model_dump() for level in body.failover_chain],
        nfr_mapping=[entry.model_dump() for entry in body.nfr_mapping],
        similarity_threshold=body.similarity_threshold,
        scoring_weights=body.scoring_weights or DEFAULT_WEIGHTS,
        created_by=principal.user_id,
        activated_at=now,
        change_reason=body.change_reason,
    )
    saved = repo.save(config)

    audit_entry = record_audit_event(
        db, event_type="routing_config_updated", actor_user_id=principal.user_id, actor_role=principal.role,
        resource_type="routing_config", resource_id=saved.config_id, previous_value=previous_value,
        new_value={"version": new_version, "similarity_threshold": body.similarity_threshold},
        change_reason=body.change_reason,
    )

    return RoutingConfigUpdateResponse(
        updated=True,
        propagated_at=now.isoformat().replace("+00:00", "Z"),
        propagation_lag_seconds=0.0,
        audit_id=audit_entry.audit_id,
    )


@router.get("/routing/history", response_model=RoutingHistoryResponse)
def routing_history(
    db: Session = Depends(get_db),
    _principal: JwtPrincipal = Depends(get_admin_or_readonly),
):
    history = RoutingRepository(db).list_history()
    entries = [
        RoutingHistoryEntry(
            config_id=c.config_id,
            version=c.version,
            is_active=c.is_active,
            created_by=c.created_by,
            created_at=c.created_at.isoformat().replace("+00:00", "Z"),
            change_reason=c.change_reason,
        )
        for c in history
    ]
    return RoutingHistoryResponse(history=entries, total=len(entries))
