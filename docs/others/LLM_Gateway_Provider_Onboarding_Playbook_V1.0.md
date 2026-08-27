# LLM Gateway — Provider Onboarding / Offboarding Playbook

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §5.7  
**Implements Plan C artifact:** C6  
**Trigger condition:** Second provider onboarded (Sprint 4+)

---

## Table of Contents

1. [Provider Adapter Interface Contract](#1-provider-adapter-interface-contract)
2. [Onboarding Checklist](#2-onboarding-checklist)
3. [Adapter Certification Test Suite](#3-adapter-certification-test-suite)
4. [Credential Management](#4-credential-management)
5. [Cost Model Registration](#5-cost-model-registration)
6. [Health Check Integration](#6-health-check-integration)
7. [Failover Chain Registration](#7-failover-chain-registration)
8. [Offboarding Checklist](#8-offboarding-checklist)

---

## 1. Provider Adapter Interface Contract

Every provider adapter must implement the following four methods exactly. No routing-layer changes are required when adding a new provider.

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

@dataclass
class CompletionRequest:
    model: str
    messages: list[dict]
    temperature: float = 1.0
    max_tokens: int = 1024
    stream: bool = False
    stop: list[str] = None
    top_p: float = 1.0

@dataclass
class CompletionResponse:
    id: str
    model: str
    provider: str
    choices: list[dict]           # [{index, message:{role,content}, finish_reason}]
    usage: dict                   # {prompt_tokens, completion_tokens, total_tokens}
    latency_ms: int
    cost_usd: float

@dataclass
class EmbedResponse:
    embedding: list[float]        # 1536-dim vector
    model: str
    provider: str
    tokens: int
    cost_usd: float

@dataclass
class HealthStatus:
    provider: str
    region: str
    status: str                   # "healthy" | "degraded" | "unhealthy"
    latency_ms: Optional[int]
    error: Optional[str]

@dataclass
class CostModel:
    provider: str
    model: str
    cost_per_1k_input_tokens_usd: float
    cost_per_1k_output_tokens_usd: float

class ProviderAdapter(ABC):

    @abstractmethod
    async def complete(self, request: CompletionRequest) -> CompletionResponse:
        """Submit a chat completion request. Must raise ProviderError on failure."""

    @abstractmethod
    async def embed(self, text: str) -> EmbedResponse:
        """Generate a 1536-dim embedding vector for the given text."""

    @abstractmethod
    async def health(self) -> HealthStatus:
        """Return current health status. Must not raise; return unhealthy on error."""

    @abstractmethod
    def cost(self, model: str) -> CostModel:
        """Return the cost model for the given model ID."""
```

### 1.1 Error mapping requirement

Every provider adapter must map provider-specific errors to gateway error codes:

| Provider error | Gateway error code | HTTP status |
|---|---|---|
| Rate limit / throttle | `provider_rate_limited` | Retry at next failover level |
| Timeout (> 450ms) | `provider_timeout` | Retry at next failover level |
| 5xx server error | `provider_error` | Retry at next failover level |
| Invalid request (4xx) | `invalid_request` | Do NOT retry; return 400 to client |
| Auth failure | `provider_auth_error` | Alert DevOps; rotate credential |
| Content filter | `content_filter` | Return 400 to client; log |

---

## 2. Onboarding Checklist

```
PRE-WORK
  [ ] Provider API documentation reviewed
  [ ] Provider account created; API key obtained
  [ ] API key stored in AWS SM: llm-gateway/prod/providers/{provider-name}
  [ ] Cost model documented (input/output tokens per $1,000)
  [ ] Rate limits confirmed (requests/min, tokens/min per tier)
  [ ] Context window sizes confirmed per model
  [ ] Streaming support confirmed per model

IMPLEMENTATION
  [ ] Adapter class created: apps/server/src/providers/{provider_name}.py
  [ ] Adapter implements all 4 interface methods (complete, embed, health, cost)
  [ ] All provider error codes mapped to gateway error codes (§1.1)
  [ ] Timeout enforced at 450ms (leave 50ms for failover overhead within 500ms SLA)
  [ ] Adapter added to provider registry: apps/server/src/providers/__init__.py
  [ ] Unit tests written: apps/server/test/unit/providers/test_{provider_name}.py

CERTIFICATION
  [ ] All 8 certification tests pass (§3)
  [ ] Integration test against live provider API passes (staging environment)
  [ ] Latency P95 measured and within acceptable range (< 2,000ms for uncached)

CONFIGURATION
  [ ] Model records created in DC-002 model registry via PUT /v1/models
  [ ] NFR scores calibrated (latency, cost, accuracy 0–1 scale)
  [ ] Health check registered (§6)
  [ ] Cost model registered (§5)
  [ ] Provider added to failover chain via PUT /v1/routing (§7)

OPERATIONAL READINESS
  [ ] Provider added to GET /v1/health subsystems list
  [ ] Provider health visible in Grafana provider-health.json dashboard
  [ ] Circuit breaker state initialised in Redis: cb:{provider}:{region}
  [ ] Runbook updated: add provider to "Provider All-Levels Failover Exhausted" runbook
  [ ] On-call briefed on provider characteristics and known failure modes

SIGN-OFF
  [ ] Platform Lead approval
  [ ] Security Architect confirmation (credential management reviewed)
  [ ] QA Lead sign-off (certification tests passed)
```

---

## 3. Adapter Certification Test Suite

All 8 tests must pass before a provider can be added to the production failover chain.

Tests committed to: `apps/server/test/integration/providers/test_certification.py`

Run command: `make provider-certify PROVIDER={provider_name} ENV=staging`

### CT-01 — Successful completion

```python
async def test_ct01_successful_completion(adapter):
    """Adapter returns a valid CompletionResponse for a well-formed request."""
    response = await adapter.complete(CompletionRequest(
        model=adapter.primary_model,
        messages=[{"role": "user", "content": "Say hello."}],
        max_tokens=50
    ))
    assert response.choices[0]["message"]["content"] != ""
    assert response.usage["prompt_tokens"] > 0
    assert response.usage["completion_tokens"] > 0
    assert response.cost_usd > 0
    assert response.latency_ms > 0
```

### CT-02 — Error mapping: rate limit

```python
async def test_ct02_rate_limit_mapped(adapter, mock_provider_rate_limit):
    """Adapter raises ProviderRateLimitError on provider 429."""
    with pytest.raises(ProviderRateLimitError):
        await adapter.complete(minimal_request)
```

### CT-03 — Error mapping: timeout

```python
async def test_ct03_timeout_enforced(adapter, mock_provider_slow):
    """Adapter raises ProviderTimeoutError after 450ms regardless of provider response time."""
    start = time.monotonic()
    with pytest.raises(ProviderTimeoutError):
        await adapter.complete(minimal_request)
    elapsed = time.monotonic() - start
    assert elapsed < 0.5, f"Timeout not enforced: {elapsed:.3f}s"
```

### CT-04 — Error mapping: 5xx

```python
async def test_ct04_5xx_mapped(adapter, mock_provider_5xx):
    """Adapter raises ProviderError on provider 5xx response."""
    with pytest.raises(ProviderError):
        await adapter.complete(minimal_request)
```

### CT-05 — Response normalisation

```python
async def test_ct05_response_normalised(adapter):
    """Response schema matches CompletionResponse dataclass exactly."""
    response = await adapter.complete(minimal_request)
    assert hasattr(response, "id")
    assert hasattr(response, "choices")
    assert response.choices[0]["finish_reason"] in ["stop", "length", "content_filter"]
    assert response.provider == adapter.provider_name
```

### CT-06 — Embedding generation

```python
async def test_ct06_embedding(adapter):
    """Adapter returns a 1536-dim float vector for text input."""
    result = await adapter.embed("What is the capital of France?")
    assert len(result.embedding) == 1536
    assert all(isinstance(x, float) for x in result.embedding)
    assert result.tokens > 0
    assert result.cost_usd >= 0
```

### CT-07 — Health check

```python
async def test_ct07_health_check(adapter):
    """Health check returns HealthStatus without raising; status in valid set."""
    status = await adapter.health()
    assert status.status in ["healthy", "degraded", "unhealthy"]
    assert status.provider == adapter.provider_name
    # health() must never raise — even if provider is down
```

### CT-08 — Cost model completeness

```python
async def test_ct08_cost_model(adapter):
    """Cost model returns non-zero values for all registered models."""
    for model_id in adapter.supported_models:
        cost = adapter.cost(model_id)
        assert cost.cost_per_1k_input_tokens_usd > 0
        assert cost.cost_per_1k_output_tokens_usd > 0
```

---

## 4. Credential Management

### 4.1 Storing provider credentials

```
1. Generate API key from provider console
2. Store in AWS SM:
   aws secretsmanager create-secret \
     --name "llm-gateway/prod/providers/{provider-name}" \
     --secret-string '{"api_key": "{key}", "endpoint": "{url}"}'
3. Grant GetSecretValue to IAM role: llm-gateway-app-role
   (done via Terraform — no manual IAM changes)
4. External Secrets Operator syncs secret to K8s within 60s
5. Pods hot-reload credentials (no restart required)
6. Verify: kubectl get secret llm-gateway-{provider}-credentials -n llm-gateway
```

### 4.2 Credential rotation schedule

| Provider | Rotation cadence | Method |
|---|---|---|
| OpenAI | Every 90 days | Manual — generate new key at platform.openai.com; update AWS SM |
| Anthropic | Every 90 days | Manual — generate new key at console.anthropic.com; update AWS SM |
| Google AI | Every 90 days | Manual — rotate service account key in GCP Console; update AWS SM |
| Azure OpenAI | Every 90 days | Manual — regenerate key in Azure Portal; update AWS SM |

Rotation procedure:
```
1. Generate new key at provider console
2. aws secretsmanager put-secret-value --name "llm-gateway/prod/providers/{name}" --secret-string '{"api_key": "{new_key}"}'
3. Wait 60s for External Secrets Operator to sync
4. Verify gateway is using new key: check /v1/health → provider status healthy
5. Revoke old key at provider console
6. Write audit record: event_type=api_key_rotated, resource_type=provider_credential
```

---

## 5. Cost Model Registration

After adapter certification, register all models in the DC-002 model registry:

```
For each model supported by the new provider:

PUT /v1/models/{model_id}
{
  "status": "active",
  "cost_per_1k_input_tokens_usd": {value from provider pricing page},
  "cost_per_1k_output_tokens_usd": {value from provider pricing page},
  "nfr_scores": {
    "latency": {0.0–1.0, derived from CT-01 latency_ms vs peer providers},
    "cost":    {0.0–1.0, relative cost score; lower cost = higher score},
    "accuracy": {0.0–1.0, based on provider benchmark data}
  }
}
```

NFR score calibration guidance:

| NFR score | Calibration method |
|---|---|
| `latency` | Measure P95 latency in CT-01 across 50 requests; normalise against current model registry (best=1.0, worst=0.0) |
| `cost` | Input `cost_per_1k_input_tokens_usd`; normalise inversely (cheapest=1.0, most expensive=0.0) |
| `accuracy` | Use public MMLU/HellaSwag benchmark score if available; otherwise use provider-stated accuracy tier (standard=0.6, high=0.8, critical=0.95) |

---

## 6. Health Check Integration

The health check worker polls each provider every 30 seconds. Register the new provider:

```python
# apps/server/src/health/health_worker.py

PROVIDER_HEALTH_CHECKS = [
    {"provider": "openai",       "region": "us-east-1", "adapter": OpenAIAdapter},
    {"provider": "anthropic",    "region": "us-east-1", "adapter": AnthropicAdapter},
    {"provider": "google",       "region": "us-east-1", "adapter": GoogleAdapter},
    # Add new provider here:
    {"provider": "{new_provider}", "region": "{region}", "adapter": NewProviderAdapter},
]
```

Health check result stored in DC-007 Redis: `health:{provider}:{region}` — Hash with `status`, `latency_ms_p50`, `latency_ms_p95`, `error_rate`, `last_check`.

Verify after registration:
```
GET /v1/health → subsystems.providers.{new_provider}.status should be "healthy"
```

---

## 7. Failover Chain Registration

Add the new provider to the routing configuration:

```
PUT /v1/routing
{
  "failover_chain": [
    { "level": 1, "strategy": "same_model_different_provider",
      "candidates": ["gpt-4-turbo@azure-openai", "gpt-4-turbo@{new_provider}"] },
    { "level": 2, "strategy": "same_model_different_region",
      "candidates": [...] },
    { "level": 3, "strategy": "same_family_different_model",
      "candidates": [...] },
    { "level": 4, "strategy": "cross_family_fallback",
      "candidates": ["claude-3-sonnet@anthropic"] }
  ],
  "change_reason": "Add {new_provider} to Level 1 failover"
}
```

Verify failover works:
```
POST /v1/admin/simulate-failure
{ "target_type": "provider", "target": "openai",
  "failure_mode": "timeout", "duration_seconds": 60 }

# Send 10 requests → verify response.metadata.provider_used = "{new_provider}"
# Check DC-001 requests table: failover_attempts=1, failover_chain contains openai/timeout
```

---

## 8. Offboarding Checklist

```
PREPARATION (at least 24h before removal)
  [ ] Confirm no active user contracts depend exclusively on this provider
  [ ] Update failover chain via PUT /v1/routing to remove provider from all levels
  [ ] Verify routing change propagated (< 30s): no traffic routed to provider
  [ ] Notify affected users if provider removal impacts model availability

DEACTIVATION
  [ ] Set all provider models to inactive: PUT /v1/models/{model_id} {"status": "inactive"}
  [ ] Verify model registry no longer returns provider models in selection
  [ ] Remove provider from health check worker (§6) — no more polling

CREDENTIAL CLEANUP
  [ ] Revoke API key at provider console immediately
  [ ] Delete AWS SM secret: aws secretsmanager delete-secret --name "llm-gateway/prod/providers/{name}" --recovery-window-in-days 7
  [ ] Verify K8s secret deleted: kubectl delete secret llm-gateway-{provider}-credentials -n llm-gateway
  [ ] Write audit record: event_type=provider_offboarded

POST-REMOVAL
  [ ] Update GET /v1/health to remove provider from subsystems list
  [ ] Update Grafana provider-health.json dashboard to remove provider panel
  [ ] Update runbooks to remove provider from incident steps
  [ ] Archive adapter code (do not delete — keep for audit lineage)
  [ ] Platform Lead sign-off
```
