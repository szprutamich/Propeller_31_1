from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session
from sqlalchemy import select, func

from app.models.request_log import RequestLog


class RequestRepository:
    def __init__(self, db: Session):
        self.db = db

    def save(self, record: RequestLog) -> RequestLog:
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def count_since(self, user_id: str, since: datetime) -> int:
        stmt = select(func.count()).select_from(RequestLog).where(
            RequestLog.user_id == user_id, RequestLog.requested_at >= since
        )
        return self.db.scalar(stmt) or 0

    def list_since(self, since: datetime, limit: int = 5000) -> list[RequestLog]:
        stmt = (
            select(RequestLog)
            .where(RequestLog.requested_at >= since)
            .order_by(RequestLog.requested_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt))

    def recent(self, limit: int = 50) -> list[RequestLog]:
        stmt = select(RequestLog).order_by(RequestLog.requested_at.desc()).limit(limit)
        return list(self.db.scalars(stmt))
