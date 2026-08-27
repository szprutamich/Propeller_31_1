"""Audit logging helper -- DC-005 mandatory events list (Data Contract §6)."""
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.repositories.audit_repository import AuditRepository


def record_audit_event(
    db: Session,
    event_type: str,
    actor_user_id: str,
    actor_role: str,
    resource_type: str,
    resource_id: str,
    previous_value: dict | None = None,
    new_value: dict | None = None,
    change_reason: str | None = None,
    actor_ip: str | None = None,
    request_id: str | None = None,
) -> AuditLog:
    repo = AuditRepository(db)
    entry = AuditLog(
        event_type=event_type,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        actor_ip=actor_ip,
        resource_type=resource_type,
        resource_id=resource_id,
        previous_value=previous_value,
        new_value=new_value,
        change_reason=change_reason,
        request_id=request_id,
    )
    return repo.record(entry)
