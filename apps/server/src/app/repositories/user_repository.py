from sqlalchemy.orm import Session
from sqlalchemy import select

from app.models.user import User


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_all(self, tier: str | None = None, status: str = "active") -> list[User]:
        stmt = select(User)
        if status:
            stmt = stmt.where(User.status == status)
        if tier:
            stmt = stmt.where(User.tier == tier)
        return list(self.db.scalars(stmt))

    def get(self, user_id: str) -> User | None:
        return self.db.get(User, user_id)

    def get_by_api_key_hash(self, api_key_hash: str) -> User | None:
        stmt = select(User).where(User.api_key_hash == api_key_hash)
        return self.db.scalars(stmt).first()

    def get_by_previous_key_hash(self, api_key_hash: str) -> User | None:
        stmt = select(User).where(User.previous_api_key_hash == api_key_hash)
        return self.db.scalars(stmt).first()

    def save(self, user: User) -> User:
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user
