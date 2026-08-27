from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.model_registry import ModelRegistry


class ModelRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_all(self) -> list[ModelRegistry]:
        return list(self.db.scalars(select(ModelRegistry)))

    def get(self, model_id: str) -> ModelRegistry | None:
        return self.db.get(ModelRegistry, model_id)

    def upsert(self, model: ModelRegistry) -> ModelRegistry:
        self.db.merge(model)
        self.db.commit()
        return self.get(model.model_id)

    def save(self, model: ModelRegistry) -> ModelRegistry:
        self.db.add(model)
        self.db.commit()
        self.db.refresh(model)
        return model
