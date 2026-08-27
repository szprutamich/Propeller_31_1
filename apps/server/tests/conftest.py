"""
Shared pytest fixtures for the LLM Gateway backend test suite.

Design notes:
- Uses a dedicated file-based SQLite DB (test.db) so state doesn't leak into the
  dev DB (llm_gateway.db) used by `uvicorn` / the seed script.
- Tables are created once per test session and dropped at the end.
- Each test function gets its own DB *transaction-scoped* session that is
  rolled back after the test, so tests never see each other's rows.
- Process-wide singletons (semantic_cache, state_store, queue_manager) are
  reset between tests so NFR/cache/rate-limit/circuit-breaker tests are
  fully isolated and deterministic.
"""
import os
import sys

os.environ.setdefault("OPENROUTER_API_KEY", "")  # force MockProvider in all tests
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-not-for-prod")

TESTS_DIR = os.path.dirname(__file__)
SRC_DIR = os.path.join(os.path.dirname(TESTS_DIR), "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.main import app  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.core.security import generate_api_key, hash_api_key, key_display_prefix  # noqa: E402
from app.models.model_registry import ModelRegistry  # noqa: E402
from app.models.user import User  # noqa: E402

TEST_DATABASE_URL = "sqlite:///./test.db"

engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="session", autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    try:
        os.remove(os.path.join(os.getcwd(), "test.db"))
    except OSError:
        pass


@pytest.fixture(autouse=True)
def _reset_singletons():
    """Ensure semantic cache / rate limiter / circuit breaker state never leaks between tests."""
    from app.services.semantic_cache import semantic_cache
    from app.services.state_store import state_store

    semantic_cache._entries.clear()
    semantic_cache._hits = 0
    semantic_cache._misses = 0
    semantic_cache._total_cost_saved = 0.0
    state_store.clear()
    yield
    semantic_cache._entries.clear()
    state_store.clear()


@pytest.fixture
def db():
    session = TestingSessionLocal()
    try:
        yield session
        # Roll back anything not explicitly committed by repository .save() calls,
        # then clean up all rows so the next test starts from an empty DB.
        session.rollback()
        for table in reversed(Base.metadata.sorted_tables):
            session.execute(table.delete())
        session.commit()
    finally:
        session.close()


@pytest.fixture
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def seeded_models(db):
    """Minimal 3-model roster covering distinct NFR profiles, mirroring scripts/seed_demo_data.py."""
    models = [
        ModelRegistry(
            model_id="fast-cheap", display_name="Fast Cheap Model", provider="openrouter",
            family="mistral", status="active", provider_model_slug="mistralai/mistral-7b-instruct:free",
            cost_per_1k_input_tokens=0.0001, cost_per_1k_output_tokens=0.0001, typical_latency_ms=300,
            nfr_score_latency=0.95, nfr_score_cost=0.95, nfr_score_accuracy=0.4,
        ),
        ModelRegistry(
            model_id="balanced", display_name="Balanced Model", provider="openrouter",
            family="llama", status="active", provider_model_slug="meta-llama/llama-3-8b-instruct:free",
            cost_per_1k_input_tokens=0.0005, cost_per_1k_output_tokens=0.0005, typical_latency_ms=700,
            nfr_score_latency=0.6, nfr_score_cost=0.6, nfr_score_accuracy=0.65,
        ),
        ModelRegistry(
            model_id="accurate-expensive", display_name="Accurate Expensive Model", provider="openrouter",
            family="gemma", status="active", provider_model_slug="google/gemma-2-9b-it:free",
            cost_per_1k_input_tokens=0.002, cost_per_1k_output_tokens=0.002, typical_latency_ms=1500,
            nfr_score_latency=0.3, nfr_score_cost=0.2, nfr_score_accuracy=0.95,
        ),
    ]
    for m in models:
        db.add(m)
    db.commit()
    return models


@pytest.fixture
def demo_user(db):
    """A single 'pro' tier user with a known plaintext API key, for gateway-auth tests."""
    plaintext_key = "llmgw_pr_testkey0000000000000000"
    user = User(
        display_name="Test Pro User",
        contact_email="pro@example.com",
        tier="pro",
        api_key_hash=hash_api_key(plaintext_key),
        api_key_prefix=key_display_prefix(plaintext_key),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user, plaintext_key


@pytest.fixture
def admin_token():
    from app.core.security import create_jwt

    token, _ = create_jwt(user_id="config-admin", role="admin")
    return token


@pytest.fixture
def readonly_token():
    from app.core.security import create_jwt

    token, _ = create_jwt(user_id="config-viewer", role="read-only")
    return token
