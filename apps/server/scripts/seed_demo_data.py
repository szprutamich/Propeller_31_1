"""
Seed script: demo model roster (Mistral/LLaMA/Gemma family via OpenRouter, per
docs/LLM_Gateway_8Hour_Hackathon_Plan_V2.0.plan.md Sprint 1) + demo users across
all 4 tiers with printed plaintext API keys for manual/CLI testing.

Run:  python scripts/seed_demo_data.py   (from apps/server, with venv active)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from datetime import datetime, timedelta, timezone  # noqa: E402

from app.core.security import generate_api_key, hash_api_key, key_display_prefix  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.models.model_registry import ModelRegistry  # noqa: E402
from app.models.user import User  # noqa: E402

MODELS = [
    dict(
        model_id="mistral-7b-instruct", display_name="Mistral 7B Instruct", provider="openrouter",
        family="mistral", provider_model_slug="liquid/lfm-2.5-2.6b:free",
        cost_per_1k_input_tokens=0.0002, cost_per_1k_output_tokens=0.0002, typical_latency_ms=650,
        context_window_tokens=32000, supports_streaming=True, supports_function_calling=False,
        supports_vision=False, nfr_score_latency=0.80, nfr_score_cost=0.90, nfr_score_accuracy=0.55,
    ),
    dict(
        model_id="mistral-small", display_name="Mistral Small", provider="openrouter",
        family="mistral", provider_model_slug="liquid/lfm-2.5-2.6b:free",
        cost_per_1k_input_tokens=0.0004, cost_per_1k_output_tokens=0.0004, typical_latency_ms=900,
        context_window_tokens=32000, supports_streaming=True, supports_function_calling=True,
        supports_vision=False, nfr_score_latency=0.65, nfr_score_cost=0.80, nfr_score_accuracy=0.70,
    ),
    dict(
        model_id="llama-3.3-70b", display_name="LLaMA 3.3 70B Instruct", provider="openrouter",
        family="llama", provider_model_slug="liquid/lfm-2.5-2.6b:free",
        cost_per_1k_input_tokens=0.0006, cost_per_1k_output_tokens=0.0006, typical_latency_ms=1400,
        context_window_tokens=128000, supports_streaming=True, supports_function_calling=True,
        supports_vision=False, nfr_score_latency=0.45, nfr_score_cost=0.55, nfr_score_accuracy=0.90,
    ),
    dict(
        model_id="llama-3.1-8b", display_name="LLaMA 3.1 8B Instruct", provider="openrouter",
        family="llama", provider_model_slug="liquid/lfm-2.5-2.6b:free",
        cost_per_1k_input_tokens=0.0001, cost_per_1k_output_tokens=0.0001, typical_latency_ms=550,
        context_window_tokens=128000, supports_streaming=True, supports_function_calling=False,
        supports_vision=False, nfr_score_latency=0.88, nfr_score_cost=0.95, nfr_score_accuracy=0.50,
    ),
    dict(
        model_id="gemma-2-9b", display_name="Gemma 2 9B Instruct", provider="openrouter",
        family="gemma", provider_model_slug="liquid/lfm-2.5-2.6b:free",
        cost_per_1k_input_tokens=0.0001, cost_per_1k_output_tokens=0.0001, typical_latency_ms=600,
        context_window_tokens=8192, supports_streaming=True, supports_function_calling=False,
        supports_vision=False, nfr_score_latency=0.85, nfr_score_cost=0.95, nfr_score_accuracy=0.55,
    ),
    dict(
        model_id="gemma-3-27b", display_name="Gemma 3 27B Instruct", provider="openrouter",
        family="gemma", provider_model_slug="liquid/lfm-2.5-2.6b:free",
        cost_per_1k_input_tokens=0.0003, cost_per_1k_output_tokens=0.0003, typical_latency_ms=1050,
        context_window_tokens=96000, supports_streaming=True, supports_function_calling=False,
        supports_vision=True, nfr_score_latency=0.55, nfr_score_cost=0.75, nfr_score_accuracy=0.80,
    ),
]

DEMO_USERS = [
    dict(display_name="Demo Free Tier App", contact_email="free-demo@llmgateway.local", tier="free"),
    dict(display_name="Demo Basic Tier App", contact_email="basic-demo@llmgateway.local", tier="basic"),
    dict(display_name="Demo Pro Tier App", contact_email="pro-demo@llmgateway.local", tier="pro"),
    dict(display_name="Demo Enterprise Tier App", contact_email="enterprise-demo@llmgateway.local", tier="enterprise"),
]


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(ModelRegistry).count() == 0:
            for m in MODELS:
                db.add(ModelRegistry(status="active", region="global", **m))
            db.commit()
            print(f"Seeded {len(MODELS)} models.")
        else:
            print("Models table already populated; skipping.")

        if db.query(User).count() == 0:
            print("\nSeeded demo users -- SAVE THESE API KEYS (shown once):\n")
            for u in DEMO_USERS:
                plaintext_key = generate_api_key(u["tier"])
                user = User(
                    display_name=u["display_name"],
                    contact_email=u["contact_email"],
                    tier=u["tier"],
                    api_key_hash=hash_api_key(plaintext_key),
                    api_key_prefix=key_display_prefix(plaintext_key),
                    api_key_expires_at=datetime.now(timezone.utc) + timedelta(days=365),
                    quota_daily_limit={"free": 1000, "basic": 20000, "pro": 200000, "enterprise": None}[u["tier"]],
                )
                db.add(user)
                db.commit()
                print(f"  tier={u['tier']:<11} user_id={user.user_id}  api_key={plaintext_key}")
        else:
            print("Users table already populated; skipping.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
