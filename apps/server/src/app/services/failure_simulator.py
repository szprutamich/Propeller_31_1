"""
Failure simulation for demo/testing (API Contract §13 `POST /v1/admin/simulate-failure`).

Lets an admin force a provider or model into a failing state for a bounded
duration, without affecting other traffic -- used to demonstrate failover live.
"""
import time
import uuid

from app.services.state_store import state_store

_KEY_PREFIX = "simulate_failure:"


def start_simulation(target_type: str, target: str, failure_mode: str, duration_seconds: int) -> dict:
    simulation_id = str(uuid.uuid4())
    now = time.time()
    record = {
        "simulation_id": simulation_id,
        "target_type": target_type,
        "target": target,
        "failure_mode": failure_mode,
        "active_from": now,
        "active_until": now + duration_seconds,
    }
    state_store.set(f"{_KEY_PREFIX}{simulation_id}", record, ttl_seconds=duration_seconds + 5)
    state_store.set(f"{_KEY_PREFIX}target:{target}", record, ttl_seconds=duration_seconds + 5)
    return record


def cancel_simulation(simulation_id: str) -> bool:
    record = state_store.get(f"{_KEY_PREFIX}{simulation_id}")
    if record is None:
        return False
    state_store.delete(f"{_KEY_PREFIX}{simulation_id}")
    state_store.delete(f"{_KEY_PREFIX}target:{record['target']}")
    return True


def is_failing(target: str) -> dict | None:
    record = state_store.get(f"{_KEY_PREFIX}target:{target}")
    if record is None:
        return None
    if time.time() > record["active_until"]:
        return None
    return record


def list_active_simulations() -> list[dict]:
    """Return all currently active (non-expired) simulations."""
    now = time.time()
    results = []
    for key in state_store.keys(_KEY_PREFIX):
        # Only look at simulation_id keys, not the target: lookup keys
        if ":target:" in key:
            continue
        record = state_store.get(key)
        if record and now <= record["active_until"]:
            results.append(record)
    return results
