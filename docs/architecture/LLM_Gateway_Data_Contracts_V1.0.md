# LLM Gateway — Data Contract Package

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §5.4, §12  
**Implements Plan A artifact:** A2  

> This document defines the normative data contracts for every entity persisted or managed  
> by the LLM Gateway Platform. Each contract specifies: fields, types, constraints, storage  
> ownership, queryability obligations, and retention policy.

---

## Table of Contents

1. [Storage Ownership Map](#1-storage-ownership-map)
2. [DC-001 — Per-Request Record](#2-dc-001--per-request-record)
3. [DC-002 — Model Registry](#3-dc-002--model-registry)
4. [DC-003 — User and Tier Record](#4-dc-003--user-and-tier-record)
5. [DC-004 — Routing and Configuration](#5-dc-004--routing-and-configuration)
6. [DC-005 — Audit Trail Record](#6-dc-005--audit-trail-record)
7. [DC-006 — Semantic Cache Entry](#7-dc-006--semantic-cache-entry)
8. [DC-007 — Operational State](#8-dc-007--operational-state)
9. [Retention Policy Matrix](#9-retention-policy-matrix)
10. [Query Obligations Summary](#10-query-obligations-summary)

---

## 1. Storage Ownership Map

| Data Contract | Primary Store | Hot/Index Store | Notes |
|---|---|---|---|
| DC-001 Per-Request Record | PostgreSQL (`requests`) | — | Partitioned by month |
| DC-002 Model Registry | PostgreSQL (`models`) | Redis (read-through cache, 30s TTL) | Read at request time; must be <10ms |
| DC-003 User and Tier | PostgreSQL (`users`) | Redis (quota counters, tier cache) | Tier propagation within 30s |
| DC-004 Routing Config | PostgreSQL (`routing_config`) | Redis (active snapshot, 30s TTL) | Config propagation within 30s |
| DC-005 Audit Trail | PostgreSQL (`audit_log`) | — | Immutable; append-only |
| DC-006 Semantic Cache | Vector Store (Qdrant) | Redis (metadata + hot embeddings) | Vector embeddings + response payloads |
| DC-007 Operational State | Redis | — | Ephemeral; survives gateway restart, not broker restart |

---

## 2. DC-001 — Per-Request Record

**RFP reference:** §5.4.1  
**Storage:** PostgreSQL table `requests`, partitioned by month (`PARTITION BY RANGE (requested_at)`)  
**Retention:** 90 days hot (partitioned); archive to S3 after 90 days; delete after 2 years (see §9)

### Schema

```sql
CREATE TABLE requests (
    request_id          UUID            NOT NULL DEFAULT gen_random_uuid(),
    user_id             UUID            NOT NULL REFERENCES users(user_id),
    api_key_prefix      VARCHAR(20)     NOT NULL,               -- first 12 chars only; never plaintext key
    requested_at        TIMESTAMPTZ     NOT NULL,               -- partition key
    completed_at        TIMESTAMPTZ,
    status              VARCHAR(20)     NOT NULL,               -- success | error | timeout | queued | dead_lettered
    model_used          VARCHAR(100),
    provider_used       VARCHAR(50),
    nfr_latency         VARCHAR(10),                            -- low | medium | high
    nfr_cost            VARCHAR(10),
    nfr_accuracy        VARCHAR(15),                            -- standard | high | critical
    selected_reason     VARCHAR(50),                            -- nfr_weighted_score | semantic_cache_hit | model_preference
    cache_hit           BOOLEAN         NOT NULL DEFAULT FALSE,
    similarity_score    NUMERIC(5,4),                           -- NULL when cache_hit=false
    cache_age_seconds   INTEGER,
    prompt_tokens       INTEGER,
    completion_tokens   INTEGER,
    total_tokens        INTEGER,
    cost_usd            NUMERIC(12,8),
    latency_ms          INTEGER,
    gateway_overhead_ms INTEGER,
    failover_attempts   SMALLINT        NOT NULL DEFAULT 0,
    failover_chain      JSONB,                                  -- [{level, model, provider, failure_reason}]
    queue_id            UUID,                                   -- NULL for synchronous requests
    error_code          VARCHAR(50),
    error_message       TEXT,
    tier_at_request     VARCHAR(20),                            -- tier snapshot at request time
    PRIMARY KEY (request_id, requested_at)
) PARTITION BY RANGE (requested_at);

-- Monthly partitions created by migration job
CREATE INDEX idx_requests_user_time     ON requests (user_id, requested_at DESC);
CREATE INDEX idx_requests_model_time    ON requests (model_used, requested_at DESC);
CREATE INDEX idx_requests_status        ON requests (status, requested_at DESC);
CREATE INDEX idx_requests_cache_hit     ON requests (cache_hit, requested_at DESC);
CREATE INDEX idx_requests_tier          ON requests (tier_at_request, requested_at DESC);
```

### Field constraints

| Field | Constraint |
|---|---|
| `request_id` | UUID v4; unique per row |
| `user_id` | Foreign key to `users.user_id`; NOT NULL |
| `api_key_prefix` | First 12 chars of hashed key for correlation; never plaintext |
| `requested_at` | UTC; partition key; NOT NULL |
| `status` | Enum: `success`, `error`, `timeout`, `queued`, `dead_lettered` |
| `failover_chain` | JSONB array; each element: `{level: int, model: str, provider: str, failure_reason: str}` |
| `cost_usd` | 8 decimal places; NULL if cost unknown |
| `similarity_score` | 4 decimal places; NULL when `cache_hit = false` |

### Queryability obligations (RFP §5.4.1)

| Query type | Implementation |
|---|---|
| Time-series aggregation (requests/min, cost/hour) | `requested_at` index + monthly partitioning enables sub-second aggregation |
| Dimensional breakdown (by model, provider, tier) | Composite indexes on `(model_used, requested_at)` and `(tier_at_request, requested_at)` |
| Cache effectiveness analysis | `cache_hit`, `similarity_score`, `cache_age_seconds` fields queryable with index |
| User usage for quota enforcement | `(user_id, requested_at)` index covers daily/monthly count queries |

---

## 3. DC-002 — Model Registry

**RFP reference:** §5.4.2  
**Storage:** PostgreSQL table `models` (source of record); Redis key `model:registry` (read-through cache, 30s TTL)  
**Retention:** Active records kept indefinitely; soft-deleted records retained 1 year then purged

### Schema

```sql
CREATE TABLE models (
    model_id                    VARCHAR(100)    PRIMARY KEY,    -- e.g. "gpt-4-turbo"
    display_name                VARCHAR(200)    NOT NULL,
    provider                    VARCHAR(50)     NOT NULL,       -- openai | anthropic | google | azure
    family                      VARCHAR(50)     NOT NULL,       -- gpt-4 | claude-3 | gemini
    status                      VARCHAR(10)     NOT NULL DEFAULT 'active', -- active | inactive
    cost_per_1k_input_tokens    NUMERIC(10,6)   NOT NULL,       -- USD
    cost_per_1k_output_tokens   NUMERIC(10,6)   NOT NULL,       -- USD
    typical_latency_ms          INTEGER         NOT NULL,
    p95_latency_ms              INTEGER,
    context_window_tokens       INTEGER         NOT NULL,
    supports_streaming          BOOLEAN         NOT NULL DEFAULT FALSE,
    supports_function_calling   BOOLEAN         NOT NULL DEFAULT FALSE,
    supports_vision             BOOLEAN         NOT NULL DEFAULT FALSE,
    nfr_score_latency           NUMERIC(4,3)    NOT NULL,       -- 0.000–1.000
    nfr_score_cost              NUMERIC(4,3)    NOT NULL,
    nfr_score_accuracy          NUMERIC(4,3)    NOT NULL,
    region                      VARCHAR(50),                    -- e.g. "us-east-1"
    endpoint_url                TEXT,                           -- provider-specific; stored in AWS SM, referenced here
    created_at                  TIMESTAMPTZ     NOT NULL DEFAULT now(),
    updated_at                  TIMESTAMPTZ     NOT NULL DEFAULT now(),
    deleted_at                  TIMESTAMPTZ                     -- soft delete
);

CREATE INDEX idx_models_status     ON models (status);
CREATE INDEX idx_models_provider   ON models (provider, status);
```

### Redis cache key

```
model:registry          → JSON array of all active model objects
model:{model_id}        → JSON object for a single model
TTL: 30 seconds (refreshed by config propagation worker on any PUT /v1/models)
```

### Read latency obligation

Model registry must be readable by the routing engine in **< 10ms** (RFP §5.4.2). Redis cache satisfies this; PostgreSQL fallback (on cache miss) is bounded by index lookup (<5ms on indexed primary key).

---

## 4. DC-003 — User and Tier Record

**RFP reference:** §5.4.3  
**Storage:** PostgreSQL table `users` (source of record); Redis keys for quota counters and tier cache  
**Retention:** Active records indefinitely; deactivated users retained 2 years then anonymised (see §9)

### Schema

```sql
CREATE TABLE users (
    user_id                 UUID            PRIMARY KEY DEFAULT gen_random_uuid(),
    display_name            VARCHAR(200)    NOT NULL,
    contact_email           VARCHAR(320)    NOT NULL,           -- for quota notifications and webhooks
    notification_webhook    TEXT,                               -- optional; overrides email for quota alerts
    tier                    VARCHAR(20)     NOT NULL DEFAULT 'free', -- free | basic | pro | enterprise
    status                  VARCHAR(10)     NOT NULL DEFAULT 'active', -- active | inactive
    api_key_hash            VARCHAR(64)     NOT NULL UNIQUE,    -- SHA-256 of plaintext key; never stored plaintext
    api_key_prefix          VARCHAR(20)     NOT NULL,           -- first 12 chars for display/correlation
    api_key_created_at      TIMESTAMPTZ     NOT NULL DEFAULT now(),
    api_key_expires_at      TIMESTAMPTZ,                        -- NULL = never expires
    api_key_revoked_at      TIMESTAMPTZ,                        -- NULL = not revoked
    quota_daily_limit       INTEGER,                            -- NULL = unlimited (enterprise)
    quota_monthly_limit     INTEGER,                            -- NULL = unlimited
    quota_reset_hour_utc    SMALLINT        NOT NULL DEFAULT 0, -- hour of day quotas reset (0 = midnight UTC)
    created_at              TIMESTAMPTZ     NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ     NOT NULL DEFAULT now(),
    deleted_at              TIMESTAMPTZ                         -- soft delete / deactivation
);

CREATE UNIQUE INDEX idx_users_api_key_hash  ON users (api_key_hash);
CREATE INDEX        idx_users_tier          ON users (tier, status);
CREATE INDEX        idx_users_status        ON users (status);
```

### Redis key patterns for quota enforcement

```
ratelimit:{user_id}:minute      → token bucket state (count + window_start)   TTL: 90s
ratelimit:{user_id}:daily       → daily request counter                        TTL: until midnight UTC
ratelimit:{user_id}:monthly     → monthly request counter                      TTL: until month end
tier:{user_id}                  → tier string (free|basic|pro|enterprise)      TTL: 35s (refreshed on tier change)
quota:notified:{user_id}:80     → flag; prevents duplicate 80% notifications   TTL: until daily reset
quota:notified:{user_id}:100    → flag; prevents duplicate 100% notifications  TTL: until daily reset
```

### Tier propagation obligation

Tier changes made via `PUT /v1/users/{user_id}/tier` must propagate to rate limit enforcement within **30 seconds** (RFP §4.5, §5.4.3). Implementation: on successful PostgreSQL write, the config propagation worker immediately updates `tier:{user_id}` in Redis.

### API key security obligations

| Obligation | Implementation |
|---|---|
| Keys stored as one-way hash only | SHA-256 of plaintext; plaintext never written to any store |
| Rotation without restart | New hash written to `users`; Redis `tier:{user_id}` invalidated; grace period managed by `api_key_revoked_at` on old record |
| Revocation without restart | `api_key_revoked_at` set; Redis revocation list `revoked_keys` SET updated immediately |
| Configurable expiry | `api_key_expires_at` checked at every authentication; enforced in gateway middleware |

---

## 5. DC-004 — Routing and Configuration

**RFP reference:** §5.4.4  
**Storage:** PostgreSQL table `routing_config` (source of record); Redis key `routing:active` (snapshot, 30s TTL)  
**Retention:** All historical versions retained indefinitely (append-only versioning); enables config rollback

### Schema

```sql
CREATE TABLE routing_config (
    config_id               UUID            PRIMARY KEY DEFAULT gen_random_uuid(),
    version                 INTEGER         NOT NULL,           -- monotonically increasing
    is_active               BOOLEAN         NOT NULL DEFAULT FALSE, -- only one row active at a time
    failover_chain          JSONB           NOT NULL,           -- ordered array of failover levels
    nfr_mapping             JSONB           NOT NULL,           -- NFR combination → model priority list
    similarity_threshold    NUMERIC(4,3)    NOT NULL DEFAULT 0.95, -- 0.700–0.990
    custom_rules            JSONB,                              -- content-based, time-based routing rules
    created_by              UUID            NOT NULL REFERENCES users(user_id),
    created_at              TIMESTAMPTZ     NOT NULL DEFAULT now(),
    activated_at            TIMESTAMPTZ,
    deactivated_at          TIMESTAMPTZ,
    change_reason           TEXT
);

CREATE INDEX idx_routing_active     ON routing_config (is_active, version DESC);
CREATE INDEX idx_routing_version    ON routing_config (version DESC);
```

### JSONB structures

**`failover_chain`** example:
```json
[
  { "level": 1, "strategy": "same_model_different_provider", "candidates": ["gpt-4-turbo@azure"] },
  { "level": 2, "strategy": "same_model_different_region",   "candidates": ["gpt-4-turbo@openai-eu"] },
  { "level": 3, "strategy": "same_family_different_model",   "candidates": ["gpt-4@openai"] },
  { "level": 4, "strategy": "cross_family_fallback",         "candidates": ["claude-3-sonnet@anthropic"] }
]
```

**`nfr_mapping`** example:
```json
[
  {
    "nfr": { "latency": "low", "cost": "low", "accuracy": "standard" },
    "primary": "gpt-3.5-turbo",
    "fallbacks": ["claude-3-haiku", "gemini-pro"]
  }
]
```

### Config propagation obligation

On `PUT /v1/routing`, the propagation worker must:
1. Write new `routing_config` row with `is_active=true`; set `is_active=false` on previous row.
2. Update `routing:active` in Redis with the new snapshot.
3. Complete steps 1–2 within **30 seconds** of the API call returning `200 OK` (RFP §4.5/§5.6).

---

## 6. DC-005 — Audit Trail Record

**RFP reference:** §5.4.5, §5.5, §12.4  
**Storage:** PostgreSQL table `audit_log` — **append-only; no UPDATE or DELETE permitted**  
**Retention:** 7 years minimum (regulatory baseline); no deletion except under legal hold process (see §9)

### Schema

```sql
CREATE TABLE audit_log (
    audit_id        UUID            PRIMARY KEY DEFAULT gen_random_uuid(),
    event_type      VARCHAR(50)     NOT NULL,   -- config_change | user_created | tier_changed |
                                                --   api_key_rotated | api_key_revoked |
                                                --   cache_invalidated | simulation_started |
                                                --   data_deleted | data_exported
    actor_user_id   UUID            NOT NULL,   -- who performed the action
    actor_role      VARCHAR(20)     NOT NULL,   -- admin | read-only | system
    actor_ip        INET,                       -- IP of the UI/API caller
    resource_type   VARCHAR(50)     NOT NULL,   -- model | routing_config | user | cache | simulation
    resource_id     VARCHAR(200)    NOT NULL,   -- ID of the affected resource
    previous_value  JSONB,                      -- state before change (NULL for create operations)
    new_value       JSONB,                      -- state after change (NULL for delete operations)
    change_reason   TEXT,                       -- operator-supplied reason
    timestamp       TIMESTAMPTZ     NOT NULL DEFAULT now(),
    request_id      UUID                        -- API request that triggered this event
);

-- Enforce append-only via revoke UPDATE/DELETE from application role
REVOKE UPDATE, DELETE ON audit_log FROM llm_gateway_app;

CREATE INDEX idx_audit_actor_time       ON audit_log (actor_user_id, timestamp DESC);
CREATE INDEX idx_audit_resource_time    ON audit_log (resource_type, resource_id, timestamp DESC);
CREATE INDEX idx_audit_event_time       ON audit_log (event_type, timestamp DESC);
```

### Mandatory events

Every one of the following actions must produce an audit record before the API response is returned:

| Event type | Trigger |
|---|---|
| `config_change` | Any `PUT /v1/routing` or `PUT /v1/models/{id}` |
| `user_created` | `POST /v1/users` |
| `tier_changed` | `PUT /v1/users/{id}/tier` |
| `api_key_rotated` | `POST /v1/users/{id}/api-key/rotate` |
| `api_key_revoked` | `DELETE /v1/users/{id}/api-key` |
| `cache_invalidated` | `DELETE /v1/cache` |
| `simulation_started` | `POST /v1/admin/simulate-failure` |
| `simulation_cancelled` | `DELETE /v1/admin/simulate-failure/{id}` |
| `data_deleted` | Any retention-driven deletion job |

---

## 7. DC-006 — Semantic Cache Entry

**RFP reference:** §5.4.6  
**Storage:** Qdrant vector collection `semantic_cache` (embeddings + payload); Redis key `cache:meta:{prompt_hash}` (hot metadata)  
**Retention:** 7-day default TTL per entry; configurable via `PUT /v1/routing` (`cache_ttl_days`)

### Qdrant collection schema

```json
{
  "collection_name": "semantic_cache",
  "vectors": {
    "size": 1536,
    "distance": "Cosine"
  },
  "payload_schema": {
    "point_id":           "uuid",
    "prompt_hash":        "keyword",
    "model_used":         "keyword",
    "provider_used":      "keyword",
    "prompt_tokens":      "integer",
    "completion_tokens":  "integer",
    "cost_usd":           "float",
    "response_payload":   "text",
    "created_at":         "datetime",
    "last_accessed_at":   "datetime",
    "hit_count":          "integer",
    "ttl_expires_at":     "datetime",
    "similarity_threshold_at_creation": "float"
  }
}
```

### Field obligations

| Field | Purpose |
|---|---|
| `point_id` | UUID v4; Qdrant point ID |
| `prompt_hash` | SHA-256 of normalised prompt text; used for exact-match short-circuit before vector search |
| `response_payload` | Serialised LLM response (gzip-compressed JSON); access-controlled per tenant/role |
| `hit_count` | Incremented on every cache hit; used for cost savings reporting |
| `ttl_expires_at` | Absolute expiry timestamp; Qdrant TTL index triggers deletion |
| `cost_usd` | Cost of the original LLM call; multiplied by `hit_count` for savings estimate |

### Redis hot metadata key

```
cache:meta:{prompt_hash}  →  {point_id, model_used, cost_usd, hit_count, ttl_expires_at}
TTL: min(remaining cache TTL, 1 hour)
```

Used to avoid a Qdrant lookup for prompts seen recently. On hit: increment `hit_count` in both Redis and Qdrant payload.

### Similarity search contract

```
1. Embed inbound prompt → 1536-dim vector (embedding model)
2. Check Redis: exact prompt_hash match → instant hit, skip vector search
3. Qdrant cosine similarity search → top-1 result
4. If similarity_score >= similarity_threshold (configurable, default 0.95):
     → cache hit; return stored response
5. Else:
     → cache miss; call LLM; store new Qdrant point + Redis meta
```

False positive control: the similarity threshold is the primary control. Default 0.95 targets < 0.1% false positive rate (AC-3.6). Threshold is runtime-configurable via Config UI without restart.

---

## 8. DC-007 — Operational State

**RFP reference:** §5.4.7  
**Storage:** Redis exclusively. All keys must survive gateway instance restart (Redis AOF persistence enabled).  
**Retention:** Keys expire naturally via TTL; no archival required.

### Rate limit state

```
ratelimit:{user_id}:minute   →  Hash { count: int, window_start: unix_ts }    TTL: 90s
ratelimit:{user_id}:daily    →  Integer (atomic INCR)                          TTL: seconds until midnight UTC
ratelimit:{user_id}:monthly  →  Integer (atomic INCR)                          TTL: seconds until month end
```

### Queue state

```
queue:depth:enterprise       →  Integer (LLEN / RabbitMQ depth mirror)         TTL: none (updated by consumer)
queue:depth:pro              →  Integer
queue:depth:basic            →  Integer
queue:depth:free             →  Integer
queue:job:{queue_id}         →  Hash { status, tier, enqueued_at, ... }        TTL: 24h after terminal state
idempotency:{key}            →  String (queue_id)                              TTL: 5 minutes
```

### Circuit breaker state (per provider)

```
cb:{provider}:{region}       →  Hash {
                                  state:          "closed|open|half_open",
                                  failure_count:  int,
                                  last_failure:   unix_ts,
                                  cooldown_until: unix_ts,
                                  half_open_count: int
                                }
TTL: none (managed by circuit breaker worker)
```

### Provider health state

```
health:{provider}:{region}   →  Hash {
                                  status:         "healthy|degraded|unhealthy",
                                  last_check:     unix_ts,
                                  latency_ms_p50: int,
                                  latency_ms_p95: int,
                                  error_rate:     float,
                                  consecutive_failures: int
                                }
TTL: 90s (refreshed every 30s by health check worker)
```

### Revocation list

```
revoked_keys                 →  Redis SET of SHA-256 hashes of revoked API keys
                                Checked on every authentication; O(1) SISMEMBER lookup
TTL: none (entries added on revoke; removed after key's natural expiry date)
```

---

## 9. Retention Policy Matrix

| Data Class | Hot Retention | Archive | Delete | Legal Hold |
|---|---|---|---|---|
| Per-request records (DC-001) | 90 days (PostgreSQL partitioned) | 90 days → 2 years (S3 Glacier) | After 2 years | Suspended on legal hold flag |
| Model registry (DC-002) | Indefinite (active); soft-delete | — | 1 year after soft-delete | N/A |
| User records (DC-003) | Indefinite (active); deactivate on offboard | — | Anonymise after 2 years inactive | Suspended on legal hold flag |
| Routing config (DC-004) | All versions retained indefinitely | — | Never (audit lineage) | N/A |
| Audit log (DC-005) | 7 years (PostgreSQL) | After 2 years → S3 Glacier | After 7 years | Suspended on legal hold flag |
| Semantic cache (DC-006) | 7 days default TTL (Qdrant) | — | Auto-expired by TTL | N/A |
| Operational state (DC-007) | Redis TTL per key (seconds to days) | — | Auto-expired by Redis TTL | N/A |
| Queue job records | 24h after terminal state (Redis) | — | Auto-expired by Redis TTL | N/A |

### Deletion workflow

Retention-driven deletion is performed by a scheduled job (`retention-cleanup` CronJob, runs nightly at 02:00 UTC):

1. Identify rows past retention window.
2. Write `data_deleted` audit record **before** deletion (DC-005 `event_type: data_deleted`).
3. Execute deletion.
4. Emit Prometheus counter `gateway_data_deletions_total{data_class, reason}`.

User-initiated deletion (right-to-remove request):
1. Operator triggers deletion via `DELETE /v1/users/{user_id}` (admin-only endpoint, defined in Phase C governance package).
2. Per-request records are anonymised (null-out `user_id`, `api_key_prefix`); not hard-deleted (preserves aggregate analytics integrity).
3. User record is soft-deleted; `contact_email` hashed; `api_key_hash` revoked.
4. Audit record written for every affected data class.

---

## 10. Query Obligations Summary

| Obligation (RFP) | Data Contract | Query | Performance Target |
|---|---|---|---|
| Requests/min time series | DC-001 | `GROUP BY date_trunc('minute', requested_at)` | < 2s for 24h window |
| Cost/hour by model | DC-001 | `GROUP BY model_used, date_trunc('hour', requested_at)` | < 2s for 24h window |
| Cache hit rate | DC-001 | `AVG(cache_hit::int)` over window | < 1s |
| Model registry at routing time | DC-002 | Redis `GET model:registry` | < 10ms |
| Tier enforcement at auth time | DC-003 | Redis `GET tier:{user_id}` + `INCR ratelimit:{user_id}:minute` | < 5ms |
| Audit trail for config change | DC-005 | `WHERE resource_type = 'routing_config' ORDER BY timestamp DESC` | < 500ms |
| Semantic cache lookup | DC-006 | Qdrant cosine search top-1 + Redis exact-hash check | P95 < 50ms |
| Provider circuit state | DC-007 | Redis `HGETALL cb:{provider}:{region}` | < 2ms |
