"""
In-process operational state store -- POC substitute for Redis (DC-007,
docs/LLM_Gateway_Data_Contracts_V1.0.md §8), per ADR-002/ADR-004.

All state below is process-local and lost on restart -- acceptable for a POC
per ADR-004. The interface (get/set/incr/ttl semantics) mirrors what a Redis
client would expose so a production cut-over only touches this module.
"""
import threading
import time
from dataclasses import dataclass, field


class StateStore:
    """Thread-safe in-memory key/value + hash store with basic TTL semantics."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._values: dict[str, tuple[object, float | None]] = {}  # key -> (value, expires_at|None)

    def _is_expired(self, key: str) -> bool:
        entry = self._values.get(key)
        if entry is None:
            return True
        _, expires_at = entry
        if expires_at is not None and time.time() > expires_at:
            del self._values[key]
            return True
        return False

    def get(self, key: str, default=None):
        with self._lock:
            if self._is_expired(key):
                return default
            return self._values[key][0]

    def set(self, key: str, value, ttl_seconds: float | None = None) -> None:
        with self._lock:
            expires_at = time.time() + ttl_seconds if ttl_seconds else None
            self._values[key] = (value, expires_at)

    def delete(self, key: str) -> None:
        with self._lock:
            self._values.pop(key, None)

    def incr(self, key: str, ttl_seconds: float | None = None) -> int:
        with self._lock:
            current = 0 if self._is_expired(key) else self._values[key][0]
            current = int(current) + 1
            expires_at = time.time() + ttl_seconds if ttl_seconds else None
            # preserve existing expiry unless not set yet
            if key in self._values and self._values[key][1] and not self._is_expired(key):
                expires_at = self._values[key][1]
            self._values[key] = (current, expires_at)
            return current

    def keys(self, prefix: str) -> list[str]:
        with self._lock:
            return [k for k in list(self._values.keys()) if k.startswith(prefix) and not self._is_expired(k)]

    def clear(self) -> None:
        with self._lock:
            self._values.clear()


# Process-wide singleton -- mirrors a single Redis connection pool.
state_store = StateStore()
