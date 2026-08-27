"""
OpenRouter provider adapter (OpenAI-compatible aggregator).

POC substitution note (ADR-001 / gap-analysis.md §3): production target is direct
per-vendor adapters (OpenAI, Anthropic, Google, Azure). For Sprints 1-2 all four
"model families" in the demo roster are served through OpenRouter's free tier,
behind this single adapter, which fully implements the same `complete / embed /
health / cost` interface -- so swapping in direct vendor adapters later requires
no changes to the routing/failover layer.
"""
import json
import logging
import time

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

from app.services.providers.base import (
    Provider,
    CompletionResult,
    EmbeddingResult,
    HealthResult,
    ProviderError,
)


class OpenRouterProvider(Provider):
    name = "openrouter"

    def __init__(
        self,
        api_key: str,
        base_url: str,
        timeout: float,
        verbose: bool = False,
        ssl_verify: bool | str = True,
    ):
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._verbose = verbose
        # True  = normal verification
        # False = skip verification (insecure, use only in dev/internal envs)
        # str   = path to a custom CA bundle (.pem)
        self._ssl_verify = ssl_verify

    def _safe_headers(self) -> dict:
        """Return headers with the Authorization token partially masked for logging."""
        hdrs = self._headers()
        token = hdrs.get("Authorization", "")
        if token.startswith("Bearer "):
            raw = token[len("Bearer "):]
            masked = raw[:6] + "****" + raw[-4:] if len(raw) > 10 else "****"
            hdrs = {**hdrs, "Authorization": f"Bearer {masked}"}
        return hdrs

    def _log_request(self, method: str, url: str, payload: dict | None = None) -> None:
        if not self._verbose:
            return
        logger.debug(
            "[OpenRouter] → %s %s\n  headers: %s\n  payload: %s",
            method.upper(),
            url,
            json.dumps(self._safe_headers(), indent=2),
            json.dumps(payload, indent=2) if payload is not None else "<none>",
        )

    def _log_response(
        self,
        method: str,
        url: str,
        resp: httpx.Response,
        elapsed_ms: int,
    ) -> None:
        if not self._verbose:
            return
        try:
            body = json.dumps(resp.json(), indent=2)
        except Exception:
            body = resp.text
        logger.debug(
            "[OpenRouter] ← %s %s  status=%s  latency=%dms\n  response: %s",
            method.upper(),
            url,
            resp.status_code,
            elapsed_ms,
            body,
        )

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://llm-gateway.local",
            "X-Title": "LLM Gateway POC",
        }

    async def complete(
        self,
        model_slug: str,
        messages: list[dict],
        temperature: float = 1.0,
        max_tokens: int = 1024,
        top_p: float = 1.0,
    ) -> CompletionResult:
        payload = {
            "model": model_slug,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "top_p": top_p,
        }
        url = f"{self._base_url}/chat/completions"
        self._log_request("POST", url, payload)
        _t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=self._timeout, verify=self._ssl_verify) as client:
                resp = await client.post(url, json=payload, headers=self._headers())
        except httpx.TimeoutException as exc:
            logger.warning("[OpenRouter] POST %s timed out: %s", url, exc)
            raise ProviderError(f"OpenRouter timeout: {exc}", failure_mode="timeout") from exc
        except httpx.HTTPError as exc:
            logger.warning("[OpenRouter] POST %s transport error: %s", url, exc)
            raise ProviderError(f"OpenRouter transport error: {exc}", failure_mode="error_5xx") from exc
        self._log_response("POST", url, resp, int((time.monotonic() - _t0) * 1000))

        if resp.status_code >= 500:
            raise ProviderError(f"OpenRouter 5xx: {resp.status_code}", failure_mode="error_5xx")
        if resp.status_code == 429:
            raise ProviderError("OpenRouter rate limited (429)", failure_mode="error_5xx")
        if resp.status_code >= 400:
            raise ProviderError(f"OpenRouter error {resp.status_code}: {resp.text}", failure_mode="error_5xx")

        data = resp.json()
        choice = data["choices"][0]
        usage = data.get("usage", {})
        return CompletionResult(
            content=choice["message"]["content"],
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            total_tokens=usage.get("total_tokens", 0),
            finish_reason=choice.get("finish_reason", "stop"),
        )

    async def embed(self, text: str, embedding_model_slug: str) -> EmbeddingResult:
        payload = {"model": embedding_model_slug, "input": text}
        url = f"{self._base_url}/embeddings"
        self._log_request("POST", url, payload)
        _t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=self._timeout, verify=self._ssl_verify) as client:
                resp = await client.post(url, json=payload, headers=self._headers())
        except httpx.HTTPError as exc:
            logger.warning("[OpenRouter] POST %s error: %s", url, exc)
            raise ProviderError(f"OpenRouter embedding error: {exc}", failure_mode="error_5xx") from exc
        self._log_response("POST", url, resp, int((time.monotonic() - _t0) * 1000))

        if resp.status_code >= 400:
            raise ProviderError(f"OpenRouter embedding error {resp.status_code}: {resp.text}")

        data = resp.json()
        vector = data["data"][0]["embedding"]
        usage = data.get("usage", {})
        return EmbeddingResult(vector=vector, prompt_tokens=usage.get("prompt_tokens", 0))

    async def health(self) -> HealthResult:
        url = f"{self._base_url}/models"
        self._log_request("GET", url)
        start = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=5.0, verify=self._ssl_verify) as client:
                resp = await client.get(url, headers=self._headers())
            latency_ms = int((time.monotonic() - start) * 1000)
            self._log_response("GET", url, resp, latency_ms)
            if resp.status_code == 200:
                return HealthResult(status="healthy", latency_ms=latency_ms)
            return HealthResult(status="degraded", latency_ms=latency_ms, note=f"HTTP {resp.status_code}")
        except httpx.HTTPError as exc:
            latency_ms = int((time.monotonic() - start) * 1000)
            logger.warning("[OpenRouter] GET %s failed: %s", url, exc)
            return HealthResult(status="unhealthy", latency_ms=latency_ms, note=str(exc))

    def cost(self, prompt_tokens: int, completion_tokens: int, cost_in: float, cost_out: float) -> float:
        return round((prompt_tokens / 1000) * cost_in + (completion_tokens / 1000) * cost_out, 8)


def build_provider() -> Provider:
    """Factory: real OpenRouter client if a key is configured, mock otherwise."""
    if settings.OPENROUTER_API_KEY:
        verbose = getattr(settings, "OPENROUTER_VERBOSE", False)
        ssl_verify = getattr(settings, "OPENROUTER_SSL_VERIFY", True)
        if ssl_verify is False:
            import warnings
            warnings.warn(
                "OPENROUTER_SSL_VERIFY=false disables certificate verification. "
                "Do not use this in production.",
                stacklevel=2,
            )
        return OpenRouterProvider(
            api_key=settings.OPENROUTER_API_KEY,
            base_url=settings.OPENROUTER_BASE_URL,
            timeout=settings.LLM_REQUEST_TIMEOUT_SECONDS,
            verbose=verbose,
            ssl_verify=ssl_verify,
        )
    from app.services.providers.mock_provider import MockProvider

    return MockProvider()
