"""
Semantic Cache Service (DC-006, docs/LLM_Gateway_Data_Contracts_V1.0.md §7;
Implementation Guide §2.1.3; API Contract §8).

POC storage substitution (ADR-004/gap-analysis.md §3): production target is
Qdrant (cosine, 1536-dim) + Redis hot metadata. Here, an in-process list holds
{embedding, payload} entries and numpy computes cosine similarity -- the public
interface (`lookup`, `store`, `stats`, `invalidate`) is identical to what a
Qdrant-backed implementation would expose.

Contract (per Data Contract §7 "Similarity search contract"):
  1. Embed inbound prompt.
  2. Exact prompt_hash match -> instant hit, skip vector search.
  3. Cosine similarity search over stored vectors -> top-1.
  4. similarity_score >= threshold -> cache hit.
  5. Else -> cache miss.
"""
import hashlib
import time
from dataclasses import dataclass, field

import numpy as np

from app.core.config import settings


@dataclass
class CacheEntry:
    point_id: str
    prompt_hash: str
    vector: np.ndarray
    model_used: str
    provider_used: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    response_payload: dict
    created_at: float
    last_accessed_at: float
    hit_count: int = 0
    ttl_expires_at: float = 0.0


@dataclass
class CacheLookupResult:
    hit: bool
    entry: CacheEntry | None = None
    similarity_score: float | None = None
    cache_age_seconds: int | None = None


class SemanticCache:
    def __init__(self, threshold: float | None = None, ttl_seconds: int | None = None, max_entries: int | None = None):
        self.threshold = threshold if threshold is not None else settings.SEMANTIC_CACHE_DEFAULT_THRESHOLD
        self.ttl_seconds = ttl_seconds or settings.SEMANTIC_CACHE_TTL_SECONDS
        self.max_entries = max_entries or settings.SEMANTIC_CACHE_MAX_ENTRIES
        self._entries: dict[str, CacheEntry] = {}
        self._hits = 0
        self._misses = 0
        self._total_cost_saved = 0.0

    @staticmethod
    def _normalise(prompt: str) -> str:
        return " ".join(prompt.strip().lower().split())

    @staticmethod
    def prompt_hash(prompt: str) -> str:
        return hashlib.sha256(SemanticCache._normalise(prompt).encode("utf-8")).hexdigest()

    def _evict_expired(self) -> None:
        now = time.time()
        expired = [k for k, v in self._entries.items() if v.ttl_expires_at < now]
        for k in expired:
            del self._entries[k]

    def _evict_lru_if_full(self) -> None:
        # Called BEFORE inserting a new entry (from `store`), so eviction must
        # trigger once we're already AT capacity (>=), not only after
        # exceeding it (>) -- otherwise the cache grows to max_entries + 1.
        if len(self._entries) < self.max_entries:
            return
        oldest_key = min(self._entries, key=lambda k: self._entries[k].last_accessed_at)
        del self._entries[oldest_key]

    def lookup(self, prompt: str, query_vector: list[float]) -> CacheLookupResult:
        self._evict_expired()

        prompt_hash = self.prompt_hash(prompt)
        exact = self._entries.get(prompt_hash)
        if exact is not None:
            exact.hit_count += 1
            exact.last_accessed_at = time.time()
            self._hits += 1
            self._total_cost_saved += exact.cost_usd
            return CacheLookupResult(
                hit=True, entry=exact, similarity_score=1.0,
                cache_age_seconds=int(time.time() - exact.created_at),
            )

        if not self._entries:
            self._misses += 1
            return CacheLookupResult(hit=False)

        query = np.array(query_vector, dtype=float)
        query_norm = np.linalg.norm(query)
        best_entry = None
        best_score = -1.0
        for entry in self._entries.values():
            denom = (np.linalg.norm(entry.vector) * query_norm) or 1e-9
            score = float(np.dot(entry.vector, query) / denom)
            if score > best_score:
                best_score = score
                best_entry = entry

        if best_entry is not None and best_score >= self.threshold:
            best_entry.hit_count += 1
            best_entry.last_accessed_at = time.time()
            self._hits += 1
            self._total_cost_saved += best_entry.cost_usd
            return CacheLookupResult(
                hit=True, entry=best_entry, similarity_score=round(best_score, 4),
                cache_age_seconds=int(time.time() - best_entry.created_at),
            )

        self._misses += 1
        return CacheLookupResult(hit=False, similarity_score=round(best_score, 4) if best_entry else None)

    def store(
        self,
        prompt: str,
        vector: list[float],
        model_used: str,
        provider_used: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_usd: float,
        response_payload: dict,
    ) -> CacheEntry:
        self._evict_lru_if_full()
        now = time.time()
        prompt_hash = self.prompt_hash(prompt)
        entry = CacheEntry(
            point_id=prompt_hash,
            prompt_hash=prompt_hash,
            vector=np.array(vector, dtype=float),
            model_used=model_used,
            provider_used=provider_used,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=cost_usd,
            response_payload=response_payload,
            created_at=now,
            last_accessed_at=now,
            hit_count=0,
            ttl_expires_at=now + self.ttl_seconds,
        )
        self._entries[prompt_hash] = entry
        return entry

    def stats(self) -> dict:
        total = self._hits + self._misses
        hit_rate = (self._hits / total * 100) if total else 0.0
        return {
            "total_entries": len(self._entries),
            "hit_rate_percent": round(hit_rate, 2),
            "miss_rate_percent": round(100 - hit_rate, 2) if total else 0.0,
            "estimated_cost_savings_usd": round(self._total_cost_saved, 4),
            "avoided_llm_calls": self._hits,
            "similarity_threshold": self.threshold,
            "cache_size_entries": len(self._entries),
        }

    def invalidate(self, invalidation_type: str, pattern: str | None = None, entry_id: str | None = None) -> int:
        if invalidation_type == "all":
            count = len(self._entries)
            self._entries.clear()
            return count
        if invalidation_type == "entry_id" and entry_id:
            if entry_id in self._entries:
                del self._entries[entry_id]
                return 1
            return 0
        if invalidation_type == "pattern" and pattern:
            import fnmatch
            to_delete = [
                k for k, v in self._entries.items()
                if fnmatch.fnmatch(v.response_payload.get("_prompt", ""), pattern)
            ]
            for k in to_delete:
                del self._entries[k]
            return len(to_delete)
        return 0

    def set_threshold(self, threshold: float) -> None:
        self.threshold = threshold


# Process-wide singleton cache instance
semantic_cache = SemanticCache()
