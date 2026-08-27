"""
Unit tests: per-model circuit breaker (app/services/circuit_breaker.py).
Reliability/Availability NFR -- protects downstream providers from repeated calls
to a model that's already failing, and self-heals after a cooldown.
"""
import time

from app.core.config import settings
from app.services import circuit_breaker


def test_starts_closed_and_available():
    assert circuit_breaker.is_available("model-a") is True
    assert circuit_breaker.get_state("model-a")["state"] == "closed"


def test_opens_after_threshold_failures():
    for _ in range(settings.CIRCUIT_BREAKER_FAILURE_THRESHOLD):
        circuit_breaker.record_failure("model-b")
    assert circuit_breaker.get_state("model-b")["state"] == "open"
    assert circuit_breaker.is_available("model-b") is False


def test_success_resets_failure_count():
    circuit_breaker.record_failure("model-c")
    circuit_breaker.record_failure("model-c")
    circuit_breaker.record_success("model-c")
    state = circuit_breaker.get_state("model-c")
    assert state["state"] == "closed"
    assert state["failure_count"] == 0


def test_transitions_to_half_open_after_cooldown(monkeypatch):
    for _ in range(settings.CIRCUIT_BREAKER_FAILURE_THRESHOLD):
        circuit_breaker.record_failure("model-d")
    assert circuit_breaker.is_available("model-d") is False

    # Fast-forward time past the cooldown window.
    future = time.time() + settings.CIRCUIT_BREAKER_COOLDOWN_SECONDS + 1
    monkeypatch.setattr(time, "time", lambda: future)

    assert circuit_breaker.is_available("model-d") is True
    assert circuit_breaker.get_state("model-d")["state"] == "half_open"


def test_reset_clears_state():
    circuit_breaker.record_failure("model-e")
    circuit_breaker.reset("model-e")
    assert circuit_breaker.get_state("model-e")["failure_count"] == 0
    assert circuit_breaker.get_state("model-e")["state"] == "closed"
