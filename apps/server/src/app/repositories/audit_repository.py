from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


class AuditRepository:
    """Append-only per DC-005 -- no update/delete methods are exposed."""

    def __init__(self, db: Session):
        self.db = db

    def record(self, entry: AuditLog) -> AuditLog:
        self.db.add(entry)
        self.db.commit()
        self.db.refresh(entry)
        return entry
