import pytest
from sqlalchemy import create_engine, inspect

TEST_DB_URL = "sqlite:///./test_migration.db"

@pytest.fixture(scope="module")
def engine():
    from app.db.base import Base
    from app.models.user import User
    from app.models.order import Order
    eng = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    yield eng
    Base.metadata.drop_all(bind=eng)

def test_users_table_exists(engine):
    inspector = inspect(engine)
    assert "users" in inspector.get_table_names()

def test_orders_table_exists(engine):
    inspector = inspect(engine)
    assert "orders" in inspector.get_table_names()

def test_users_columns(engine):
    inspector = inspect(engine)
    cols = {c["name"] for c in inspector.get_columns("users")}
    assert {"id", "name", "email", "hashed_password", "is_active", "created_at"}.issubset(cols)

def test_orders_columns(engine):
    inspector = inspect(engine)
    cols = {c["name"] for c in inspector.get_columns("orders")}
    assert {"id", "user_id", "status", "total", "created_at"}.issubset(cols)
