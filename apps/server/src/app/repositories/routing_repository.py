from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.routing_config import RoutingConfig


class RoutingRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_active(self) -> RoutingConfig | None:
        stmt = select(RoutingConfig).where(RoutingConfig.is_active.is_(True))
        return self.db.scalars(stmt).first()

    def list_history(self, limit: int = 50) -> list[RoutingConfig]:
        stmt = select(RoutingConfig).order_by(RoutingConfig.version.desc()).limit(limit)
        return list(self.db.scalars(stmt))

    def latest_version(self) -> int:
        stmt = select(RoutingConfig).order_by(RoutingConfig.version.desc())
        latest = self.db.scalars(stmt).first()
        return latest.version if latest else 0

    def save(self, config: RoutingConfig) -> RoutingConfig:
        self.db.add(config)
        self.db.commit()
        self.db.refresh(config)
        return config

    def deactivate_all(self) -> None:
        stmt = select(RoutingConfig).where(RoutingConfig.is_active.is_(True))
        for row in self.db.scalars(stmt):
            row.is_active = False
        self.db.commit()
