"""
Circuit breaker per provider/model (DC-007 `cb:{provider}:{region}`,
docs/LLM_Gateway_Data_Contracts_V1.0.md §8; Implementation Guide §2.1.2).

POC: 5 consecutive failures -> open for 60 seconds (ADR-004 defaults), then
half-open (one trial call allowed) before closing again on success.
"""
import time

from app.core.config import settings
from app.services.state_store import state_store

CLOSED, OPEN, HALF_OPEN = "closed", "open", "half_open"


def _key(model_id: str) -> str:
    return f"cb:{model_id}"


def get_state(model_id: str) -> dict:
    return state_store.get(_key(model_id), default={
        "state": CLOSED,
        "failure_count": 0,
        "last_failure": None,
        "cooldown_until": None,
        "half_open_count": 0,
    })


def is_available(model_id: str) -> bool:
    st = get_state(model_id)
    if st["state"] == OPEN:
        if st["cooldown_until"] and time.time() >= st["cooldown_until"]:
            st["state"] = HALF_OPEN
            state_store.set(_key(model_id), st)
            return True
        return False
    return True


def record_success(model_id: str) -> None:
    state_store.set(_key(model_id), {
        "state": CLOSED,
        "failure_count": 0,
        "last_failure": None,
        "cooldown_until": None,
        "half_open_count": 0,
    })


def record_failure(model_id: str) -> None:
    st = get_state(model_id)
    failure_count = st["failure_count"] + 1
    new_state = st["state"]
    cooldown_until = st["cooldown_until"]

    if failure_count >= settings.CIRCUIT_BREAKER_FAILURE_THRESHOLD or st["state"] == HALF_OPEN:
        new_state = OPEN
        cooldown_until = time.time() + settings.CIRCUIT_BREAKER_COOLDOWN_SECONDS

    state_store.set(_key(model_id), {
        "state": new_state,
        "failure_count": failure_count,
        "last_failure": time.time(),
        "cooldown_until": cooldown_until,
        "half_open_count": 0,
    })


def reset(model_id: str) -> None:
    state_store.delete(_key(model_id))
