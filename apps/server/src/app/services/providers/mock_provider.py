"""
Deterministic mock provider -- automatic fallback used whenever
`OPENROUTER_API_KEY` is not configured (or a live call fails unexpectedly in a
way unrelated to routing/failover logic under test). This keeps the whole
system -- and all automated tests -- runnable fully offline, without any
paid/external dependency, while exercising the exact same interface a real
provider would (ADR-001).
"""
import asyncio
import hashlib
import time

from app.services.providers.base import (
    Provider,
    CompletionResult,
    EmbeddingResult,
    HealthResult,
)


class MockProvider(Provider):
    name = "mock"

    async def complete(
        self,
        model_slug: str,
        messages: list[dict],
        temperature: float = 1.0,
        max_tokens: int = 1024,
        top_p: float = 1.0,
    ) -> CompletionResult:
        await asyncio.sleep(0.02)  # simulate small network latency
        last_user_msg = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        reply = (
            f"[mock:{model_slug}] Simulated response to: "
            f"{last_user_msg[:200]}"
        )
        prompt_tokens = max(1, sum(len(m["content"].split()) for m in messages))
        completion_tokens = max(1, len(reply.split()))
        return CompletionResult(
            content=reply,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            finish_reason="stop",
        )

    async def embed(self, text: str, embedding_model_slug: str) -> EmbeddingResult:
        await asyncio.sleep(0.005)
        # Deterministic pseudo-embedding derived from text hash -- stable across
        # calls for the same text so cosine similarity behaves sensibly in tests.
        digest = hashlib.sha256(text.strip().lower().encode("utf-8")).digest()
        vector = [((b / 255.0) * 2 - 1) for b in digest]  # 32-dim vector in [-1, 1]
        # pad/repeat to a fixed 128-dim vector for consistency
        vector = (vector * 4)[:128]
        return EmbeddingResult(vector=vector, prompt_tokens=max(1, len(text.split())))

    async def health(self) -> HealthResult:
        return HealthResult(status="healthy", latency_ms=5, note="mock provider")

    def cost(self, prompt_tokens: int, completion_tokens: int, cost_in: float, cost_out: float) -> float:
        return round((prompt_tokens / 1000) * cost_in + (completion_tokens / 1000) * cost_out, 8)
