"""
Provider abstraction interface (ADR-001, docs/adr/ADR-001-layered-stateless-provider-abstraction.md).

Every LLM provider integration -- OpenRouter today, direct OpenAI/Anthropic/Google/
Azure adapters in production -- implements this interface. The routing/failover
layer never depends on a concrete provider; it only calls `complete`, `embed`,
`health`, and `cost`. Adding a provider therefore never requires touching the
routing layer.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class CompletionResult:
    content: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    finish_reason: str = "stop"


@dataclass
class EmbeddingResult:
    vector: list[float]
    prompt_tokens: int


@dataclass
class HealthResult:
    status: str  # healthy | degraded | unhealthy
    latency_ms: int
    note: str | None = None


class ProviderError(Exception):
    """Raised by a Provider implementation on any call failure (timeout, 5xx, etc.)."""

    def __init__(self, message: str, failure_mode: str = "error_5xx"):
        self.failure_mode = failure_mode  # timeout | error_5xx | latency_spike
        super().__init__(message)


class Provider(ABC):
    """Common `complete / embed / health / cost` interface (ADR-001)."""

    name: str

    @abstractmethod
    async def complete(
        self,
        model_slug: str,
        messages: list[dict],
        temperature: float = 1.0,
        max_tokens: int = 1024,
        top_p: float = 1.0,
    ) -> CompletionResult:
        ...

    @abstractmethod
    async def embed(self, text: str, embedding_model_slug: str) -> EmbeddingResult:
        ...

    @abstractmethod
    async def health(self) -> HealthResult:
        ...

    @abstractmethod
    def cost(self, prompt_tokens: int, completion_tokens: int, cost_in: float, cost_out: float) -> float:
        ...
