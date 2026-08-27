# LLM Gateway — API Contract Package

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §5.3  
**Implements Plan A artifact:** A1  

> This document defines the normative HTTP API contract for the LLM Gateway Platform.  
> All endpoints are versioned under `/v1`. A full OpenAPI 3.1 YAML specification must be  
> delivered as a Phase 5 submission artefact; this document is the contract baseline for  
> implementation and testing from Sprint 1 onward.

---

## Table of Contents

1. [Global Conventions](#1-global-conventions)
2. [Authentication](#2-authentication)
3. [Common Headers](#3-common-headers)
4. [Common Error Model](#4-common-error-model)
5. [Primary Completion Endpoint](#5-primary-completion-endpoint)
6. [Async Queue Contract](#6-async-queue-contract)
7. [Health Endpoint](#7-health-endpoint)
8. [Semantic Cache Endpoints](#8-semantic-cache-endpoints)
9. [Analytics Endpoints](#9-analytics-endpoints)
10. [Model Configuration Endpoints](#10-model-configuration-endpoints)
11. [Routing Configuration Endpoints](#11-routing-configuration-endpoints)
12. [User Management Endpoints](#12-user-management-endpoints)
13. [Failover Testing Endpoint](#13-failover-testing-endpoint)
14. [Rate Limit Response Headers](#14-rate-limit-response-headers)
15. [Endpoint Summary Table](#15-endpoint-summary-table)

---

## 1. Global Conventions

| Convention | Value |
|---|---|
| Base URL | `https://{gateway-host}/v1` |
| Protocol | HTTPS only (TLS 1.3); HTTP connections are rejected with `301 Moved Permanently` |
| API versioning | URL path prefix `/v1`; future breaking changes increment to `/v2` |
| Content type | `application/json` for all request and response bodies |
| Character encoding | UTF-8 |
| Date/time format | ISO 8601 with timezone: `2026-08-27T14:32:00Z` |
| Identifiers | UUID v4 for all system-generated IDs |
| Idempotency scope | `Idempotency-Key` header honoured on `POST /v1/chat/completions` only |
| Pagination | Cursor-based; parameters `limit` (default 50, max 200) and `cursor` |
| Tracing | Every response includes `X-Request-Id` (gateway-assigned UUID) and `X-Trace-Id` (OTel trace ID) |

---

## 2. Authentication

### Gateway API (client applications)

All requests to `/v1/chat/completions` and `/v1/queue/*` must include:

```
Authorization: Bearer {api_key}
```

- API keys are validated against a one-way hash stored in PostgreSQL.
- Invalid or missing keys return `401 Unauthorized`.
- Revoked keys return `401 Unauthorized` with `error.code: api_key_revoked`.
- Expired keys return `401 Unauthorized` with `error.code: api_key_expired`.

### Admin / Config / Analytics API

All requests to `/v1/models/*`, `/v1/routing/*`, `/v1/users/*`, `/v1/admin/*`, and `/v1/analytics/*` must include a JWT session token issued by the Configuration UI authentication flow:

```
Authorization: Bearer {jwt_session_token}
```

- JWT tokens carry role claims: `user`, `admin`, or `read-only`.
- Requests to write endpoints (`PUT`, `POST`, `DELETE`) from a `read-only` role return `403 Forbidden`.
- Token expiry returns `401 Unauthorized` with `error.code: token_expired`.

---

## 3. Common Headers

### Request headers

| Header | Required | Values | Description |
|---|---|---|---|
| `Authorization` | ✅ Yes | `Bearer {token}` | API key or JWT |
| `Content-Type` | ✅ Yes (on POST/PUT) | `application/json` | Request body type |
| `X-NFR-Latency` | ⬜ Optional | `low \| medium \| high` | Latency preference; defaults to `medium` |
| `X-NFR-Cost` | ⬜ Optional | `low \| medium \| high` | Cost preference; defaults to `medium` |
| `X-NFR-Accuracy` | ⬜ Optional | `standard \| high \| critical` | Accuracy preference; defaults to `standard` |
| `X-Model-Preference` | ⬜ Optional | e.g. `gpt-4` | Preferred model hint; honoured if available and policy permits |
| `X-Context-Window` | ⬜ Optional | `4k \| 8k \| 16k \| 32k \| 128k` | Minimum context window required |
| `X-Stream-Required` | ⬜ Optional | `true \| false` | Whether streaming response is required |
| `Idempotency-Key` | ⬜ Optional | UUID or client string (max 128 chars) | Prevents duplicate queued jobs on retry |

### Response headers (on every response)

| Header | Description |
|---|---|
| `X-Request-Id` | Gateway-assigned UUID for this request |
| `X-Trace-Id` | OpenTelemetry trace ID for distributed tracing |
| `X-RateLimit-Limit` | Per-minute request quota for the authenticated API key |
| `X-RateLimit-Remaining` | Remaining requests in the current minute window |
| `X-RateLimit-Reset` | Unix timestamp when the rate limit window resets |

---

## 4. Common Error Model

All error responses share the following structure:

```json
{
  "error": {
    "code": "string",
    "message": "string",
    "details": {}
  },
  "request_id": "uuid-v4",
  "timestamp": "ISO-8601"
}
```

### Standard error codes

| HTTP Status | `error.code` | Meaning |
|---|---|---|
| 400 | `invalid_request` | Malformed JSON, missing required field, or invalid parameter value |
| 400 | `invalid_nfr_header` | NFR header value not in allowed set |
| 401 | `missing_credentials` | No `Authorization` header provided |
| 401 | `invalid_api_key` | API key not recognised |
| 401 | `api_key_revoked` | API key has been revoked |
| 401 | `api_key_expired` | API key has passed its expiry date |
| 401 | `token_expired` | JWT session token has expired |
| 403 | `forbidden` | Authenticated role does not permit this operation |
| 404 | `not_found` | Resource (queue_id, model_id, user_id) does not exist |
| 409 | `idempotency_conflict` | `Idempotency-Key` matches a request with a different payload |
| 422 | `validation_error` | Request body fails schema validation |
| 429 | `quota_exceeded` | Daily quota exhausted for the API key |
| 429 | `rate_limit_exceeded` | Per-minute rate limit exceeded and queue is at capacity |
| 500 | `internal_error` | Unexpected gateway error |
| 502 | `provider_error` | All providers in failover chain returned errors |
| 503 | `service_unavailable` | Gateway is temporarily unavailable |
| 504 | `provider_timeout` | All providers timed out; no cached result available |

---

## 5. Primary Completion Endpoint

### `POST /v1/chat/completions`

Submits a chat completion request to the gateway. The gateway selects the optimal model based on NFR headers, checks the semantic cache, applies rate limiting, and either:
- Returns a synchronous completion response (`200 OK`), or
- Enqueues the request and returns `202 Queued` if rate limits are reached.

#### Request body

```json
{
  "messages": [
    {
      "role": "system | user | assistant",
      "content": "string"
    }
  ],
  "temperature": 0.7,
  "max_tokens": 500,
  "stream": false,
  "stop": ["string"],
  "top_p": 1.0,
  "frequency_penalty": 0.0,
  "presence_penalty": 0.0
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `messages` | array | ✅ Yes | Conversation history; min 1 item |
| `messages[].role` | string | ✅ Yes | `system`, `user`, or `assistant` |
| `messages[].content` | string | ✅ Yes | Message text; max 128,000 tokens (enforced per model context window) |
| `temperature` | float | ⬜ No | 0.0–2.0; default 1.0 |
| `max_tokens` | integer | ⬜ No | 1–model max; default 1024 |
| `stream` | boolean | ⬜ No | Default `false`; overridden by `X-Stream-Required: true` |
| `stop` | array of strings | ⬜ No | Up to 4 stop sequences |
| `top_p` | float | ⬜ No | 0.0–1.0; default 1.0 |
| `frequency_penalty` | float | ⬜ No | -2.0–2.0; default 0.0 |
| `presence_penalty` | float | ⬜ No | -2.0–2.0; default 0.0 |

#### Synchronous success response — `200 OK`

```json
{
  "id": "chatcmpl-{uuid}",
  "object": "chat.completion",
  "created": 1724763120,
  "model": "gpt-4-turbo",
  "provider": "openai",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "string"
      },
      "finish_reason": "stop | length | content_filter"
    }
  ],
  "usage": {
    "prompt_tokens": 120,
    "completion_tokens": 85,
    "total_tokens": 205
  },
  "metadata": {
    "cache_hit": false,
    "similarity_score": null,
    "cache_age_seconds": null,
    "latency_ms": 1234,
    "gateway_overhead_ms": 45,
    "cost_usd": 0.00412,
    "failover_attempts": 0,
    "failover_chain": [],
    "selected_model": "gpt-4-turbo",
    "selected_provider": "openai",
    "selected_reason": "nfr_weighted_score",
    "nfr_latency": "medium",
    "nfr_cost": "low",
    "nfr_accuracy": "high",
    "request_id": "uuid-v4",
    "queue_id": null
  }
}
```

#### Cache hit response — `200 OK`

When `cache_hit: true`, the following metadata fields are populated:

```json
{
  "metadata": {
    "cache_hit": true,
    "similarity_score": 0.978,
    "cache_age_seconds": 3402,
    "latency_ms": 38,
    "gateway_overhead_ms": 38,
    "cost_usd": 0.0,
    "failover_attempts": 0,
    "selected_model": "gpt-4-turbo",
    "selected_provider": "openai",
    "selected_reason": "semantic_cache_hit"
  }
}
```

#### Queued response — `202 Accepted`

Returned when the request has been accepted into the RabbitMQ priority queue because rate limits are reached.

```json
{
  "queue_id": "uuid-v4",
  "status": "queued",
  "status_url": "/v1/queue/{queue_id}/status",
  "retry_after_seconds": 8,
  "position_estimate": 12,
  "tier": "basic",
  "enqueued_at": "2026-08-27T14:32:00Z",
  "expires_at": "2026-08-27T14:32:30Z",
  "request_id": "uuid-v4"
}
```

| Field | Description |
|---|---|
| `queue_id` | Stable UUID for tracking; returned on idempotent re-submissions |
| `status_url` | Fully-qualified polling URL |
| `retry_after_seconds` | Estimated wait before polling is useful |
| `position_estimate` | Approximate queue depth at time of enqueue (best-effort) |
| `expires_at` | TTL expiry; after this the job moves to dead-letter queue |

---

## 6. Async Queue Contract

### Queue lifecycle state machine

```
         enqueue
            │
            ▼
        ┌───────┐
        │QUEUED │──── TTL expired ────►┌──────────────┐
        └───┬───┘                      │ DEAD_LETTERED│
            │ consumer picks up        └──────────────┘
            ▼                                 ▲
        ┌──────────┐                          │
        │PROCESSING│── max retries exceeded ──┘
        └────┬─────┘
             │
      ┌──────┴──────┐
      │             │
      ▼             ▼
  ┌───────┐    ┌────────┐
  │COMPLET│    │ FAILED │
  └───────┘    └────────┘
```

**States:**

| State | Description |
|---|---|
| `queued` | Request is waiting in RabbitMQ priority queue |
| `processing` | A consumer worker has picked up the request and is calling the LLM provider |
| `completed` | LLM response received; result stored and available |
| `failed` | All retry attempts exhausted; provider errors on all retries |
| `expired` | Message TTL elapsed before a worker could process it |
| `dead_lettered` | Message moved to DLQ (either expired or failed); available for replay |

### `GET /v1/queue/{queue_id}/status`

Polls the status of a queued request. Returns the current state and, when completed, the full completion response.

#### Path parameters

| Parameter | Type | Description |
|---|---|---|
| `queue_id` | UUID | The `queue_id` returned in the `202 Accepted` response |

#### Response — `200 OK`

```json
{
  "queue_id": "uuid-v4",
  "status": "queued | processing | completed | failed | expired | dead_lettered",
  "tier": "basic",
  "enqueued_at": "2026-08-27T14:32:00Z",
  "expires_at": "2026-08-27T14:32:30Z",
  "processing_started_at": null,
  "completed_at": null,
  "retry_count": 0,
  "result": null,
  "error": null
}
```

When `status: completed`, `result` contains the full completion response object (same schema as `200 OK` from `POST /v1/chat/completions`).  
When `status: failed` or `dead_lettered`, `error` contains:

```json
{
  "error": {
    "code": "provider_error | provider_timeout | max_retries_exceeded",
    "message": "string",
    "failed_providers": ["openai", "anthropic"]
  }
}
```

#### Error responses

| Status | Condition |
|---|---|
| `404 Not Found` | `queue_id` does not exist or status record has been purged (retention: 24h after terminal state) |
| `401 Unauthorized` | Caller's API key does not match the key that submitted the queued request |

### Status record retention

| Terminal state | Retention after reaching terminal state |
|---|---|
| `completed` | 24 hours |
| `failed` | 24 hours |
| `expired` | 24 hours |
| `dead_lettered` | 7 days (available for replay via admin endpoint) |

### Idempotency behaviour

- If a request is submitted with an `Idempotency-Key` that matches an active or recently completed job, the gateway returns the existing `queue_id` and current status without creating a new job.
- If the same `Idempotency-Key` is submitted with a different request body, `409 Conflict` is returned.
- Idempotency keys are tracked in Redis with a 5-minute TTL.

---

## 7. Health Endpoint

### `GET /v1/health`

Returns the operational status of all gateway subsystems. Does not require authentication.

#### Response — `200 OK` (all healthy)

```json
{
  "status": "healthy | degraded | unhealthy",
  "timestamp": "2026-08-27T14:32:00Z",
  "version": "1.1.0",
  "subsystems": {
    "database": {
      "status": "healthy",
      "latency_ms": 3
    },
    "redis": {
      "status": "healthy",
      "latency_ms": 1
    },
    "vector_store": {
      "status": "healthy",
      "latency_ms": 12
    },
    "queue": {
      "status": "healthy",
      "broker": "rabbitmq",
      "queue_depth_total": 42,
      "consumer_count": 8
    },
    "providers": {
      "openai": { "status": "healthy", "latency_ms": 312 },
      "anthropic": { "status": "healthy", "latency_ms": 289 },
      "google": { "status": "degraded", "latency_ms": 1402, "note": "elevated latency" }
    }
  }
}
```

- `status: degraded` — one or more non-critical subsystems are unhealthy but the gateway is processing requests.
- `status: unhealthy` — a critical subsystem (database, redis, or all providers) is down; gateway cannot serve requests.
- Returns `503 Service Unavailable` with the same body schema when `status: unhealthy`.

---

## 8. Semantic Cache Endpoints

### `GET /v1/cache/stats`

Returns cache effectiveness statistics. Requires `admin` or `read-only` role.

#### Response — `200 OK`

```json
{
  "total_entries": 18432,
  "hit_rate_percent": 38.4,
  "miss_rate_percent": 61.6,
  "estimated_cost_savings_usd": 1284.72,
  "avoided_llm_calls": 52310,
  "similarity_threshold": 0.95,
  "average_lookup_latency_ms": 22,
  "p95_lookup_latency_ms": 47,
  "cache_size_mb": 2048,
  "oldest_entry_age_seconds": 604312,
  "window": "all_time"
}
```

### `DELETE /v1/cache`

Invalidates cache entries matching a pattern or identifier. Requires `admin` role.

#### Request body

```json
{
  "invalidation_type": "pattern | entry_id | all",
  "pattern": "string (glob, used when invalidation_type=pattern)",
  "entry_id": "uuid (used when invalidation_type=entry_id)",
  "reason": "string (logged in audit trail)"
}
```

#### Response — `200 OK`

```json
{
  "invalidated_count": 142,
  "invalidation_type": "pattern",
  "pattern": "What is*",
  "requested_by": "admin@example.com",
  "timestamp": "2026-08-27T14:32:00Z"
}
```

---

## 9. Analytics Endpoints

### `GET /v1/analytics/metrics`

Returns aggregated KPI metrics for dashboard consumption. Requires `admin` or `read-only` role.

#### Query parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `window` | string | `24h` | Time window: `1h`, `24h`, `7d`, `30d` |
| `model` | string | — | Filter by model ID |
| `provider` | string | — | Filter by provider |
| `tier` | string | — | Filter by user tier: `free`, `basic`, `pro`, `enterprise` |

#### Response — `200 OK`

```json
{
  "window": "24h",
  "from": "2026-08-26T14:32:00Z",
  "to": "2026-08-27T14:32:00Z",
  "kpis": {
    "total_requests": 284910,
    "cache_hit_rate_percent": 38.4,
    "average_latency_ms": 843,
    "p95_latency_ms": 1820,
    "p99_latency_ms": 2910,
    "estimated_cost_usd": 1284.72,
    "estimated_savings_usd": 782.14,
    "error_rate_percent": 0.04,
    "active_models": 9,
    "total_tokens": 128400000
  },
  "model_distribution": [
    { "model": "gpt-4-turbo", "provider": "openai", "request_count": 98420, "percent": 34.5 }
  ],
  "tier_distribution": [
    { "tier": "pro", "request_count": 142000, "percent": 49.8 }
  ],
  "time_series": [
    { "timestamp": "2026-08-27T13:00:00Z", "requests": 12840, "p95_latency_ms": 1750, "cache_hit_rate_percent": 40.2 }
  ]
}
```

### `POST /v1/analytics/chat`

Accepts a natural language query and returns a structured analytics response with chart data. Requires `admin` or `read-only` role.

#### Request body

```json
{
  "question": "Which model had the lowest average latency last week?",
  "session_id": "uuid-v4 (for multi-turn context)",
  "conversation_history": [
    { "role": "user", "content": "Show me cost by model" },
    { "role": "assistant", "content": "...", "sql_used": "SELECT ..." }
  ]
}
```

#### Response — `200 OK`

```json
{
  "session_id": "uuid-v4",
  "answer": "Claude 3 Haiku had the lowest average latency at 312ms last week.",
  "sql_used": "SELECT model, AVG(latency_ms) FROM requests WHERE ...",
  "data": [
    { "model": "claude-3-haiku", "avg_latency_ms": 312 },
    { "model": "gpt-3.5-turbo", "avg_latency_ms": 389 }
  ],
  "chart": {
    "type": "bar",
    "x_axis": "model",
    "y_axis": "avg_latency_ms",
    "title": "Average Latency by Model (Last 7 Days)"
  },
  "query_intent": "latency_comparison",
  "confidence": 0.94,
  "latency_ms": 1840
}
```

### `GET /v1/analytics/export`

Exports the currently displayed analytics metrics as a downloadable file. Requires `admin` or `read-only` role.

#### Query parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `format` | string | `csv` | Export format: `csv` or `pdf` |
| `window` | string | `24h` | Time window: `1h`, `24h`, `7d`, `30d` |
| `model` | string | — | Filter by model ID |
| `provider` | string | — | Filter by provider |
| `tier` | string | — | Filter by tier |

#### Response — `200 OK`

Returns a file download.

| Format | Content-Type | Filename |
|---|---|---|
| `csv` | `text/csv` | `llm-gateway-metrics-{window}-{date}.csv` |
| `pdf` | `application/pdf` | `llm-gateway-metrics-{window}-{date}.pdf` |

CSV structure (one row per minute bucket):

```
timestamp,total_requests,cache_hit_rate_percent,p95_latency_ms,cost_usd,error_rate_percent,model_used,provider_used,tier
2026-08-27T14:00:00Z,1284,38.4,1820,5.12,0.03,gpt-4-turbo,openai,pro
```

PDF structure: gateway-branded report with KPI summary table, model distribution chart, latency time series, cost breakdown table.

#### Error responses

| Status | Condition |
|---|---|
| `400 Bad Request` | Invalid `format` value |
| `422 Unprocessable Entity` | Time window produces no data |

---

### Analytics SQL Allowlist

All SQL generated by the NL→SQL pipeline is validated against the following allowlist before execution. Any generated SQL that references a table, column, or operation not in this allowlist is rejected with a `422 Unprocessable Entity` error — the user receives a clarification prompt instead of a database error.

#### Permitted tables and columns

| Table | Permitted columns |
|---|---|
| `requests` | `request_id`, `user_id`, `requested_at`, `completed_at`, `status`, `model_used`, `provider_used`, `nfr_latency`, `nfr_cost`, `nfr_accuracy`, `selected_reason`, `cache_hit`, `similarity_score`, `cache_age_seconds`, `prompt_tokens`, `completion_tokens`, `total_tokens`, `cost_usd`, `latency_ms`, `gateway_overhead_ms`, `failover_attempts`, `tier_at_request`, `error_code` |
| `models` | `model_id`, `display_name`, `provider`, `family`, `status`, `cost_per_1k_input_tokens_usd`, `cost_per_1k_output_tokens_usd`, `typical_latency_ms`, `p95_latency_ms`, `context_window_tokens`, `nfr_score_latency`, `nfr_score_cost`, `nfr_score_accuracy` |
| `users` | `user_id`, `tier`, `status`, `api_key_created_at`, `api_key_expires_at`, `quota_daily_limit`, `quota_monthly_limit` |

#### Prohibited columns (never accessible via analytics chat)

| Column | Reason |
|---|---|
| `users.api_key_hash` | Credential — DC-F restricted |
| `users.contact_email` | PII — DC-B restricted |
| `users.display_name` | PII — DC-B restricted |
| `requests.failover_chain` | JSONB; not useful for aggregation; excluded to prevent injection via JSONB operators |
| Any system catalogue table (`pg_*`, `information_schema.*`) | Schema exposure risk |

#### Permitted SQL operations

- `SELECT` only — `INSERT`, `UPDATE`, `DELETE`, `DROP`, `CREATE`, `TRUNCATE`, `GRANT`, `EXECUTE` are prohibited
- `GROUP BY`, `ORDER BY`, `HAVING`, `LIMIT`, `OFFSET` — permitted
- Aggregate functions: `COUNT`, `SUM`, `AVG`, `MIN`, `MAX`, `PERCENTILE_CONT`, `PERCENTILE_DISC` — permitted
- `date_trunc`, `now()`, `INTERVAL` — permitted for time window filtering
- `JOIN` between permitted tables only — permitted
- Subqueries referencing permitted tables only — permitted
- `EXPLAIN` / `EXPLAIN ANALYSE` — prohibited
- Any function not in the above list — prohibited

---

## 10. Model Configuration Endpoints

### `GET /v1/models`

Lists all registered models. Requires `admin` or `read-only` role.

#### Response — `200 OK`

```json
{
  "models": [
    {
      "model_id": "gpt-4-turbo",
      "provider": "openai",
      "family": "gpt-4",
      "display_name": "GPT-4 Turbo",
      "status": "active | inactive",
      "cost_per_1k_input_tokens_usd": 0.01,
      "cost_per_1k_output_tokens_usd": 0.03,
      "typical_latency_ms": 1200,
      "context_window_tokens": 128000,
      "capabilities": {
        "streaming": true,
        "function_calling": true,
        "vision": true
      },
      "nfr_scores": {
        "latency": 0.72,
        "cost": 0.45,
        "accuracy": 0.95
      },
      "updated_at": "2026-08-27T10:00:00Z"
    }
  ],
  "total": 12
}
```

### `PUT /v1/models/{model_id}`

Updates model configuration (status, cost, NFR scores). Requires `admin` role. All changes are written to the audit log.

#### Request body

```json
{
  "status": "active | inactive",
  "cost_per_1k_input_tokens_usd": 0.01,
  "cost_per_1k_output_tokens_usd": 0.03,
  "nfr_scores": {
    "latency": 0.72,
    "cost": 0.45,
    "accuracy": 0.95
  }
}
```

#### Response — `200 OK`

Returns the updated model object. Change is propagated to gateway routing within 30 seconds.

---

## 11. Routing Configuration Endpoints

### `GET /v1/routing`

Returns current routing rules and failover chain. Requires `admin` or `read-only` role.

#### Response — `200 OK`

```json
{
  "failover_chain": [
    { "level": 1, "description": "Same model, different provider", "models": ["gpt-4-turbo@azure"] },
    { "level": 2, "description": "Same model, different region", "models": ["gpt-4-turbo@openai-eu"] },
    { "level": 3, "description": "Different model, same family", "models": ["gpt-4@openai"] },
    { "level": 4, "description": "Different model family", "models": ["claude-3-sonnet@anthropic"] }
  ],
  "nfr_mapping": [
    {
      "nfr": { "latency": "low", "cost": "low", "accuracy": "standard" },
      "primary": "gpt-3.5-turbo",
      "fallbacks": ["claude-3-haiku", "gemini-pro"]
    }
  ],
  "similarity_threshold": 0.95,
  "propagated_at": "2026-08-27T14:00:00Z"
}
```

### `PUT /v1/routing`

Updates routing rules and failover chain. Requires `admin` role. Propagates to gateway within 30 seconds.

#### Request body

```json
{
  "failover_chain": [ ],
  "nfr_mapping": [ ],
  "similarity_threshold": 0.93,
  "change_reason": "string (logged in audit trail)"
}
```

#### Response — `200 OK`

```json
{
  "updated": true,
  "propagated_at": "2026-08-27T14:32:05Z",
  "propagation_lag_seconds": 5,
  "audit_id": "uuid-v4"
}
```

---

## 12. User Management Endpoints

### `GET /v1/users`

Lists all users and their tier/quota status. Requires `admin` role.

#### Query parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `tier` | string | — | Filter by tier |
| `status` | string | `active` | `active` or `inactive` |
| `limit` | integer | 50 | Page size (max 200) |
| `cursor` | string | — | Cursor for next page |

#### Response — `200 OK`

```json
{
  "users": [
    {
      "user_id": "uuid-v4",
      "display_name": "Acme Corp Integration",
      "tier": "pro",
      "status": "active",
      "api_key_prefix": "llmgw_pr_****8f2a",
      "api_key_expires_at": "2027-08-27T00:00:00Z",
      "quota": {
        "daily_limit": 500000,
        "monthly_limit": null,
        "daily_used": 142800,
        "daily_remaining": 357200,
        "daily_reset_at": "2026-08-28T00:00:00Z"
      },
      "usage_today": {
        "requests": 4820,
        "tokens": 142800,
        "cost_usd": 5.84
      },
      "created_at": "2026-01-15T09:00:00Z",
      "updated_at": "2026-08-27T12:00:00Z"
    }
  ],
  "total": 284,
  "next_cursor": "string"
}
```

### `POST /v1/users`

Creates a new user and generates an API key. Requires `admin` role.

#### Request body

```json
{
  "display_name": "string",
  "tier": "free | basic | pro | enterprise",
  "contact_email": "user@example.com",
  "api_key_expires_days": 365
}
```

#### Response — `201 Created`

```json
{
  "user_id": "uuid-v4",
  "display_name": "string",
  "tier": "pro",
  "api_key": "llmgw_pr_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
  "api_key_prefix": "llmgw_pr_****xxxx",
  "api_key_expires_at": "2027-08-27T00:00:00Z",
  "created_at": "2026-08-27T14:32:00Z"
}
```

> ⚠️ The plaintext `api_key` is returned **once only** at creation. It is not stored in plaintext and cannot be recovered. The user must copy it immediately.

### `PUT /v1/users/{user_id}/tier`

Changes a user's tier. Requires `admin` role. Rate limit enforcement updates within 30 seconds.

#### Request body

```json
{
  "tier": "free | basic | pro | enterprise",
  "change_reason": "string (logged in audit trail)"
}
```

#### Response — `200 OK`

```json
{
  "user_id": "uuid-v4",
  "previous_tier": "basic",
  "new_tier": "pro",
  "effective_at": "2026-08-27T14:32:05Z",
  "propagation_lag_seconds": 5,
  "audit_id": "uuid-v4"
}
```

### `POST /v1/users/{user_id}/api-key/rotate`

Rotates the API key for a user without revoking the current key immediately. Requires `admin` role. The previous key remains valid for a configurable grace period (default 1 hour) to allow in-flight requests to complete.

#### Request body

```json
{
  "grace_period_minutes": 60,
  "new_expires_days": 365
}
```

#### Response — `200 OK`

```json
{
  "user_id": "uuid-v4",
  "new_api_key": "llmgw_pr_yyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyy",
  "new_api_key_prefix": "llmgw_pr_****yyyy",
  "new_api_key_expires_at": "2027-08-27T00:00:00Z",
  "previous_key_revokes_at": "2026-08-27T15:32:00Z",
  "audit_id": "uuid-v4"
}
```

### `DELETE /v1/users/{user_id}/api-key`

Immediately revokes the current API key. All in-flight requests using the key will complete; new requests will receive `401 api_key_revoked`. Requires `admin` role.

#### Response — `200 OK`

```json
{
  "user_id": "uuid-v4",
  "revoked_at": "2026-08-27T14:32:00Z",
  "audit_id": "uuid-v4"
}
```

---

## 13. Failover Testing Endpoint

### `POST /v1/admin/simulate-failure`

Simulates a provider or model failure for testing purposes. Does not affect live traffic to other providers. Requires `admin` role.

#### Request body

```json
{
  "target_type": "provider | model",
  "target": "openai | gpt-4-turbo",
  "failure_mode": "timeout | error_5xx | latency_spike",
  "duration_seconds": 120,
  "reason": "string (logged in audit trail)"
}
```

#### Response — `200 OK`

```json
{
  "simulation_id": "uuid-v4",
  "target_type": "provider",
  "target": "openai",
  "failure_mode": "timeout",
  "active_from": "2026-08-27T14:32:00Z",
  "active_until": "2026-08-27T14:34:00Z",
  "audit_id": "uuid-v4"
}
```

### `DELETE /v1/admin/simulate-failure/{simulation_id}`

Cancels an active failure simulation before its duration expires. Requires `admin` role.

---

## 13a. Dead-Letter Queue Endpoints

### `GET /v1/admin/queue/dlq`

Lists messages currently held in dead-letter queues across all tiers. Requires `admin` role.

#### Query parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `tier` | string | — | Filter by tier: `free`, `basic`, `pro`, `enterprise` |
| `limit` | integer | 50 | Page size (max 200) |
| `cursor` | string | — | Cursor for next page |

#### Response — `200 OK`

```json
{
  "dead_letters": [
    {
      "queue_id": "uuid-v4",
      "tier": "basic",
      "enqueued_at": "2026-08-27T14:32:00Z",
      "dead_lettered_at": "2026-08-27T14:32:30Z",
      "dead_letter_reason": "ttl_expired | max_retries_exceeded",
      "retry_count": 3,
      "payload_summary": {
        "model": "gpt-4-turbo",
        "prompt_tokens_estimate": 120,
        "nfr_latency": "low"
      }
    }
  ],
  "total": 14,
  "next_cursor": "string"
}
```

### `POST /v1/admin/queue/replay/{queue_id}`

Replays a single dead-lettered message by re-enqueuing it at its original tier priority. The replayed message receives a fresh TTL. Requires `admin` role.

#### Path parameters

| Parameter | Type | Description |
|---|---|---|
| `queue_id` | UUID | The `queue_id` of the dead-lettered message to replay |

#### Request body

```json
{
  "reason": "string (logged in audit trail)"
}
```

#### Response — `202 Accepted`

```json
{
  "queue_id": "uuid-v4",
  "status": "queued",
  "tier": "basic",
  "status_url": "/v1/queue/{queue_id}/status",
  "replayed_at": "2026-08-27T15:00:00Z",
  "audit_id": "uuid-v4"
}
```

#### Error responses

| Status | Condition |
|---|---|
| `404 Not Found` | `queue_id` does not exist in any DLQ |
| `409 Conflict` | Message has already been replayed or discarded |

### `DELETE /v1/admin/queue/dlq/{queue_id}`

Permanently discards a dead-lettered message without replaying it. Use when the original request is no longer relevant. Requires `admin` role.

#### Response — `200 OK`

```json
{
  "queue_id": "uuid-v4",
  "discarded_at": "2026-08-27T15:00:00Z",
  "audit_id": "uuid-v4"
}
```

---

## 14. Rate Limit Response Headers

Every response from `/v1/chat/completions` includes:

| Header | Example | Description |
|---|---|---|
| `X-RateLimit-Limit` | `500` | Per-minute request limit for the authenticated API key's tier |
| `X-RateLimit-Remaining` | `487` | Remaining requests in the current minute window |
| `X-RateLimit-Reset` | `1724763180` | Unix timestamp when the window resets |

When daily quota reaches 80% and 100%, the gateway sends a notification to the registered contact email for the API key (or webhook if configured). Notification payload:

```json
{
  "event": "quota_warning_80 | quota_exhausted_100",
  "user_id": "uuid-v4",
  "tier": "pro",
  "daily_limit": 500000,
  "daily_used": 400000,
  "daily_remaining": 100000,
  "daily_reset_at": "2026-08-28T00:00:00Z",
  "timestamp": "2026-08-27T14:32:00Z"
}
```

---

## 15. Endpoint Summary Table

| Method | Path | Auth | Role | RFP Reference |
|---|---|---|---|---|
| `POST` | `/v1/chat/completions` | API Key | `user` | §4.1, §4.2, §4.3, §4.4, §5.3 |
| `GET` | `/v1/queue/{queue_id}/status` | API Key | `user` | §4.4, §5.3 |
| `GET` | `/v1/health` | None | — | §5.3, Phase 1 Gate |
| `GET` | `/v1/cache/stats` | JWT | `admin`, `read-only` | §4.3, §5.3 |
| `DELETE` | `/v1/cache` | JWT | `admin` | §4.3, §5.3 |
| `GET` | `/v1/analytics/metrics` | JWT | `admin`, `read-only` | §4.7, §5.3 |
| `POST` | `/v1/analytics/chat` | JWT | `admin`, `read-only` | §4.8, §5.3 |
| `GET` | `/v1/models` | JWT | `admin`, `read-only` | §4.6, §5.3, §5.4.2 |
| `PUT` | `/v1/models/{model_id}` | JWT | `admin` | §4.6, §5.3 |
| `GET` | `/v1/routing` | JWT | `admin`, `read-only` | §4.6, §5.3 |
| `PUT` | `/v1/routing` | JWT | `admin` | §4.5, §4.6, §5.3 |
| `GET` | `/v1/users` | JWT | `admin` | §4.6, §5.3, §5.4.3 |
| `POST` | `/v1/users` | JWT | `admin` | §4.6, §5.3 |
| `PUT` | `/v1/users/{user_id}/tier` | JWT | `admin` | §4.5, §4.6, §5.3 |
| `POST` | `/v1/users/{user_id}/api-key/rotate` | JWT | `admin` | §5.5 |
| `DELETE` | `/v1/users/{user_id}/api-key` | JWT | `admin` | §5.5 |
| `POST` | `/v1/admin/simulate-failure` | JWT | `admin` | §4.2, §5.3 |
| `DELETE` | `/v1/admin/simulate-failure/{id}` | JWT | `admin` | §4.2, §5.3 |
| `GET` | `/v1/admin/queue/dlq` | JWT | `admin` | §4.4, §5.3, ADR-006 |
| `POST` | `/v1/admin/queue/replay/{queue_id}` | JWT | `admin` | §4.4, §5.3, ADR-006 |
| `DELETE` | `/v1/admin/queue/dlq/{queue_id}` | JWT | `admin` | §4.4, §5.3 |
| `GET` | `/v1/analytics/export` | JWT | `admin`, `read-only` | §4.7, §5.3 |
| `GET` | `/v1/routing/history` | JWT | `admin`, `read-only` | §4.5, §4.6, §5.3 |
