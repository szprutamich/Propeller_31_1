"""
POST/DELETE /v1/admin/simulate-failure, /v1/admin/queue/dlq* (§13, §13a).
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.dependencies import JwtPrincipal, get_admin, get_admin_or_readonly
from app.db.session import get_db
from app.schemas.common import GatewayError
from app.services import failure_simulator
from app.services.audit_service import record_audit_event
from app.services.queue_service import queue_manager

router = APIRouter()


class SimulateFailureRequest(BaseModel):
    target_type: str
    target: str
    failure_mode: str
    duration_seconds: int = 120
    reason: str | None = None


@router.get("/admin/simulate-failure")
def list_active_simulations(
    _principal: JwtPrincipal = Depends(get_admin_or_readonly),
):
    """Return all currently active failure simulations (survives page refresh)."""
    from datetime import datetime, timezone
    sims = failure_simulator.list_active_simulations()
    return {
        "simulations": [
            {
                "simulation_id": s["simulation_id"],
                "target_type": s["target_type"],
                "target": s["target"],
                "failure_mode": s["failure_mode"],
                "active_from": datetime.fromtimestamp(s["active_from"], tz=timezone.utc).isoformat().replace("+00:00", "Z"),
                "active_until": datetime.fromtimestamp(s["active_until"], tz=timezone.utc).isoformat().replace("+00:00", "Z"),
            }
            for s in sims
        ],
        "total": len(sims),
    }


@router.post("/admin/simulate-failure")
def simulate_failure(
    body: SimulateFailureRequest,
    db: Session = Depends(get_db),
    principal: JwtPrincipal = Depends(get_admin),
):
    record = failure_simulator.start_simulation(body.target_type, body.target, body.failure_mode, body.duration_seconds)
    audit_entry = record_audit_event(
        db, event_type="failure_simulation_started", actor_user_id=principal.user_id, actor_role=principal.role,
        resource_type=body.target_type, resource_id=body.target, new_value=record, change_reason=body.reason,
    )
    return {
        "simulation_id": record["simulation_id"],
        "target_type": record["target_type"],
        "target": record["target"],
        "failure_mode": record["failure_mode"],
        "active_from": datetime.fromtimestamp(record["active_from"], tz=timezone.utc).isoformat().replace("+00:00", "Z"),
        "active_until": datetime.fromtimestamp(record["active_until"], tz=timezone.utc).isoformat().replace("+00:00", "Z"),
        "audit_id": audit_entry.audit_id,
    }


@router.delete("/admin/simulate-failure/{simulation_id}")
def cancel_simulation(
    simulation_id: str,
    db: Session = Depends(get_db),
    principal: JwtPrincipal = Depends(get_admin),
):
    cancelled = failure_simulator.cancel_simulation(simulation_id)
    if not cancelled:
        raise GatewayError(404, "not_found", f"simulation_id '{simulation_id}' does not exist")
    record_audit_event(
        db, event_type="failure_simulation_cancelled", actor_user_id=principal.user_id, actor_role=principal.role,
        resource_type="simulation", resource_id=simulation_id,
    )
    return {"cancelled": True, "simulation_id": simulation_id}


@router.get("/admin/queue/dlq")
def list_dlq(
    tier: str | None = Query(default=None),
    limit: int = Query(default=50, le=200),
    _principal: JwtPrincipal = Depends(get_admin),
):
    jobs = queue_manager.list_dead_letters(tier)[:limit]
    dead_letters = [
        {
            "queue_id": j["queue_id"],
            "tier": j["tier"],
            "enqueued_at": datetime.fromtimestamp(j["enqueued_at"], tz=timezone.utc).isoformat().replace("+00:00", "Z"),
            "dead_lettered_at": datetime.fromtimestamp(j.get("completed_at") or j["enqueued_at"], tz=timezone.utc).isoformat().replace("+00:00", "Z"),
            "dead_letter_reason": j.get("dead_letter_reason"),
            "retry_count": j.get("retry_count", 0),
            "payload_summary": {
                "model": (j.get("payload") or {}).get("body", {}).get("model"),
                "nfr_latency": (j.get("payload") or {}).get("nfr_headers", {}).get("x-nfr-latency"),
            },
        }
        for j in jobs
    ]
    return {"dead_letters": dead_letters, "total": len(dead_letters), "next_cursor": None}


@router.post("/admin/queue/replay/{queue_id}")
def replay_dlq(
    queue_id: str,
    db: Session = Depends(get_db),
    principal: JwtPrincipal = Depends(get_admin),
):
    job = queue_manager.replay(queue_id)
    if job is None:
        raise GatewayError(404, "not_found", f"queue_id '{queue_id}' not found in DLQ")
    audit_entry = record_audit_event(
        db, event_type="dlq_message_replayed", actor_user_id=principal.user_id, actor_role=principal.role,
        resource_type="queue_job", resource_id=queue_id,
    )
    return {
        "queue_id": job.queue_id, "status": job.status, "tier": job.tier,
        "status_url": f"/v1/queue/{job.queue_id}/status",
        "replayed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "audit_id": audit_entry.audit_id,
    }


@router.delete("/admin/queue/dlq/{queue_id}")
def discard_dlq(
    queue_id: str,
    db: Session = Depends(get_db),
    principal: JwtPrincipal = Depends(get_admin),
):
    discarded = queue_manager.discard(queue_id)
    if not discarded:
        raise GatewayError(404, "not_found", f"queue_id '{queue_id}' not found in DLQ")
    audit_entry = record_audit_event(
        db, event_type="dlq_message_discarded", actor_user_id=principal.user_id, actor_role=principal.role,
        resource_type="queue_job", resource_id=queue_id,
    )
    return {
        "queue_id": queue_id,
        "discarded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "audit_id": audit_entry.audit_id,
    }
