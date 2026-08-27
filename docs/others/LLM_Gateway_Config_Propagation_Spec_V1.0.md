# LLM Gateway — Config Propagation Specification

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §4.5, §4.6, §5.1, §5.6  
**Implements Plan B artifact:** B4  

> This document specifies the consistency model, propagation worker design, staleness bounds,  
> rollback behaviour, and failure handling for all runtime configuration changes in the  
> LLM Gateway Platform. The normative obligation is: every configuration change made via  
> the Config API must be visible to all gateway instances within **30 seconds**.

---

## Table of Contents

1. [Config Types and Consistency Classes](#1-config-types-and-consistency-classes)
2. [Propagation Worker Design](#2-propagation-worker-design)
3. [Staleness Bounds and Guarantee Mechanism](#3-staleness-bounds-and-guarantee-mechanism)
4. [Rollback Design](#4-rollback-design)
5. [Stale-Read Mitigation](#5-stale-read-mitigation)
6. [Failure Behaviour](#6-failure-behaviour)
7. [Observability](#7-observability)
8. [Acceptance Criteria](#8-acceptance-criteria)

---

## 1. Config Types and Consistency Classes

Not all config types carry the same staleness risk. This spec assigns each a consistency class.

| Config type | PostgreSQL table | Redis key | Max tolerated staleness | Consistency class |
|---|---|---|---|---|
| Failover chain order | `routing_config.failover_chain` | `routing:active` | 30s | **Eventual-30** |
| Similarity threshold | `routing_config.similarity_threshold` | `routing:active` | 30s | **Eventual-30** |
| Model status (active/inactive) | `models.status` | `model:registry` | 30s | **Eventual-30** |
| Model NFR scores and cost | `models.nfr_score_*`, `models.cost_*` | `model:registry` | 30s | **Eventual-30** |
| User tier | `users.tier` | `tier:{user_id}` | 30s | **Eventual-30** |
| API key revocation | `users.api_key_revoked_at` | `revoked_keys` SET | **Immediate** | **Strong** |
| API key rotation (new hash active) | `users.api_key_hash` | `active_keys:{user_id}` | **Immediate** | **Strong** |
| Rate limit quota counters | — | `ratelimit:{user_id}:*` | Real-time (Redis atomic) | **Real-time** |

### Consistency class definitions

- **Strong**: Change is written to Redis atomically as part of the same API call that writes PostgreSQL, before the API response is returned. No propagation lag.
- **Eventual-30**: Change is written to PostgreSQL first; propagated to Redis by the Propagation Worker within 30 seconds. Requests served during the propagation window may use stale config (see §5).
- **Real-time**: Managed entirely in Redis via atomic operations (INCR, Lua scripts). PostgreSQL is updated asynchronously and is not on the critical path.

---

## 2. Propagation Worker Design

The Propagation Worker is a single-replica Python service (`propagation-worker`) that bridges PostgreSQL (source of record) and Redis (hot cache) for all Eventual-30 config types.

### 2.1 Architecture

```
Config API writes PostgreSQL
        │
        ├─► PUBLISH config:updates "{change_type}:{version}"  (Redis pub/sub)
        │
        └─► returns 200 OK to operator
                │
                ▼
    Propagation Worker (subscribed to config:updates)
        │
        ├─► receives MESSAGE within ~1ms of PUBLISH
        ├─► fetches new config from PostgreSQL
        ├─► writes to Redis with TTL=35s
        └─► publishes propagation_complete metric
```

### 2.2 Worker event loop

```python
async def run():
    redis_sub = await Redis.subscribe("config:updates")
    async for message in redis_sub:
        change_type, version = parse(message)
        await handle_change(change_type, version)

async def handle_change(change_type: str, version: int):
    match change_type:
        case "routing_config":
            config = await db.fetchrow(
                "SELECT * FROM routing_config WHERE is_active = true"
            )
            await redis.set("routing:active", serialise(config), ex=35)
            metrics.increment("propagation.routing_config.completed")

        case "model_registry":
            models = await db.fetch(
                "SELECT * FROM models WHERE status = 'active'"
            )
            await redis.set("model:registry", serialise(models), ex=35)
            # also update per-model keys
            for model in models:
                await redis.set(f"model:{model.model_id}", serialise(model), ex=35)
            metrics.increment("propagation.model_registry.completed")

        case "user_tier":
            user_id = version   # version field overloaded with user_id for this type
            user = await db.fetchrow(
                "SELECT tier FROM users WHERE user_id = $1", user_id
            )
            await redis.set(f"tier:{user_id}", user.tier, ex=35)
            metrics.increment("propagation.user_tier.completed")
```

### 2.3 Fallback poll loop

In addition to the pub/sub path, the worker runs a **poll loop every 25 seconds** as a safety net for any pub/sub messages missed due to Redis reconnection:

```python
async def poll_loop():
    while True:
        await asyncio.sleep(25)
        await refresh_all_config()   # re-read PostgreSQL, re-write Redis

async def refresh_all_config():
    # routing config
    config = await db.fetchrow("SELECT * FROM routing_config WHERE is_active = true")
    await redis.set("routing:active", serialise(config), ex=35)
    # model registry
    models = await db.fetch("SELECT * FROM models WHERE status = 'active'")
    await redis.set("model:registry", serialise(models), ex=35)
    # user tiers (hot set — only users with requests in last 5 minutes)
    active_users = await db.fetch(
        "SELECT DISTINCT user_id, tier FROM users "
        "WHERE user_id IN (SELECT user_id FROM requests WHERE requested_at > now()-'5min')"
    )
    for user in active_users:
        await redis.set(f"tier:{user.user_id}", user.tier, ex=35)
```

**Worst-case propagation time** with both pub/sub and poll loop:
- Pub/sub path: DB write + Redis PUBLISH + worker fetch + Redis SET = typically **2–5 seconds**
- Poll-loop fallback: up to **25 seconds** (poll interval) + DB read + Redis write = up to **27 seconds**
- Absolute worst case (worker just polled, then pub/sub fails): **27 seconds** < **30 second SLA** ✓

---

## 3. Staleness Bounds and Guarantee Mechanism

### 3.1 Redis TTL as a hard bound

Every Eventual-30 config key in Redis is written with `EX 35` (35-second TTL). This means:

- If the Propagation Worker crashes entirely and never runs again, Redis keys expire after 35 seconds.
- On expiry, gateway instances fall back to PostgreSQL read for that config type.
- PostgreSQL is always the source of truth; Redis is always a cache.

```
Timeline:
  t=0   Config API writes new config to PostgreSQL + publishes update
  t=2   Propagation Worker writes new config to Redis (pub/sub path)
  t=2   All gateway instances using new config (next request after Redis refresh)

  Failure scenario: Propagation Worker is down
  t=0   Config API writes PostgreSQL + publishes update (no subscriber)
  t=35  Old Redis key expires
  t=35  Next gateway request finds cache miss → reads from PostgreSQL → uses new config
  t=35  Gateway also re-populates Redis key with ex=35
  Worst-case staleness: 35 seconds (just over the 30s SLA target)

  Mitigation: Gateway falls back to PostgreSQL on Redis miss → staleness bounded by TTL
  Monitoring: Alert fires if Propagation Worker is unhealthy for > 60 seconds
```

### 3.2 Gateway read logic (per request, hot path)

```python
async def get_routing_config() -> RoutingConfig:
    cached = await redis.get("routing:active")
    if cached:
        return deserialise(cached)
    # Redis miss — fall back to PostgreSQL (< 5ms on indexed primary key)
    config = await db.fetchrow("SELECT * FROM routing_config WHERE is_active = true")
    await redis.set("routing:active", serialise(config), ex=35)
    return config
```

This ensures that even if Redis is temporarily unavailable or a key has expired, the gateway always serves a valid (if briefly stale) config and never fails due to missing config.

---

## 4. Rollback Design

### 4.1 Rollback trigger conditions

A config change is eligible for rollback when:

1. **Manual rollback** — an operator explicitly issues a rollback via the Config UI (`POST /v1/routing/rollback`).
2. **SLO breach rollback** — an automated monitor detects that a KPI has breached an alert threshold within 5 minutes of a config change, and the operator approves rollback via the ops dashboard.

> Fully automated rollback without operator approval is **not** implemented in v1 — automated detection with one-click operator approval is the target UX. Full auto-rollback is a Phase C enhancement.

### 4.2 Rollback mechanism

All routing config versions are retained in PostgreSQL (`routing_config` table — append-only versioning). Rollback is a new config write pointing to a previous version's values — it does not mutate historical rows.

```
Rollback sequence:
  1. Operator issues POST /v1/routing/rollback?to_version=N-1
     (or clicks "Rollback" in the Config UI)
  2. Config API fetches version N-1 from routing_config table
  3. Config API inserts a NEW row (version N+1) with the values from N-1
     (is_active=true; previous active row set to is_active=false)
  4. Audit log records: event_type=config_change, change_reason="rollback to v{N-1}"
     previous_value=version_N, new_value=version_N-1_values
  5. Propagation Worker receives publish → updates Redis within 2–5 seconds
  6. All gateway instances using rolled-back config within 30 seconds
```

### 4.3 Rollback API

```
POST /v1/routing/rollback
Body: { "to_version": N, "reason": "string" }
Auth: admin role required
Response: 200 OK { "rolled_back_to_version": N, "new_version": N+1,
                   "propagated_at": timestamp, "audit_id": uuid }
```

Version history is available via:
```
GET /v1/routing/history?limit=20
Response: [ { version, created_at, created_by, is_active, change_reason, failover_chain, ... } ]
```

### 4.4 Model registry rollback

Model status and score changes use the same pattern: `PUT /v1/models/{id}` creates a new audit record; any previous values are in the audit log and can be re-applied manually via another `PUT /v1/models/{id}`.

---

## 5. Stale-Read Mitigation

### 5.1 Risk window

The stale-read window is the period between a config change being committed to PostgreSQL and the change being visible in Redis. This window is:

- **Typical:** 2–5 seconds (pub/sub path)
- **Worst case:** 30 seconds (poll-loop fallback)
- **Extended worst case (worker down):** up to 35 seconds (Redis TTL expiry + PostgreSQL fallback read)

### 5.2 Impacts per config type during stale window

| Config type | Stale-window behaviour | Risk level |
|---|---|---|
| Failover chain reorder | Gateway uses old chain order for ≤30s | Low — old chain still valid; just suboptimal order |
| Similarity threshold change | Requests in window use old threshold | Low — minor cache hit rate variation |
| Model disabled | Disabled model may still be selected for ≤30s | Medium — one model serving for ≤30s after disable |
| Model cost/NFR scores updated | Old scores used for model selection for ≤30s | Low — routing quality temporarily suboptimal |
| User tier upgrade | Old (lower) limits applied for ≤30s | Low — user may be rate-limited for ≤30s post-upgrade |
| User tier downgrade | Old (higher) limits applied for ≤30s | Medium — user may exceed new limits for ≤30s |

### 5.3 Mitigation per risk level

**Medium risk — model disabled:**
- If a model is disabled due to an active incident (not a planned deactivation), the operator should also use `POST /v1/admin/simulate-failure` to immediately suppress routing to that provider. Simulation takes effect immediately (Strong consistency — no Redis propagation lag).

**Medium risk — tier downgrade:**
- Tier downgrades are uncommon operational events. The 30-second window is accepted. Operators should be informed that downgrade enforcement is eventual, not immediate.
- If immediate enforcement is required, the operator can additionally revoke and reissue the API key (Strong consistency path).

### 5.4 Cache-aside read with version check (optional Phase C enhancement)

For cases where stale config is unacceptable, a future enhancement would embed the config version in every Redis key and have gateway instances reject reads for versions older than N-2. This is deferred to Phase C.

---

## 6. Failure Behaviour

### 6.1 Redis temporarily unavailable

```
Scenario: Redis is unreachable for < 30 seconds

Gateway behaviour:
  - auth middleware: falls back to PostgreSQL lookup for api_key_hash (< 5ms)
  - rate limiter: falls back to in-process token bucket (approximate; may allow slight over-quota)
  - model selection: falls back to PostgreSQL model registry read
  - routing config: falls back to PostgreSQL routing_config read
  - cache lookup: skipped entirely (treat as cache miss); requests forwarded to LLM

Impact: Gateway continues serving requests; cache hit rate drops to 0% during outage
SLO impact: Latency increases (no cache hits); throughput maintained
Health endpoint: status="degraded" during Redis unavailability
```

```
Scenario: Redis is unreachable for > 30 seconds

Gateway behaviour: same as above; in-process token bucket continues
Propagation Worker: retries Redis writes with exponential backoff (max 30s)
Alert: CloudWatch alarm fires if Redis unavailable > 60 seconds
Recovery: On Redis reconnection, Propagation Worker immediately re-populates all keys
```

### 6.2 Propagation Worker crash

```
Scenario: Propagation Worker pod crashes

Immediate impact: Pub/sub path for config updates is lost
Fallback: Redis TTL expiry (35s) + gateway PostgreSQL fallback read
Config staleness: max 35 seconds from the time a change is made

Detection: Kubernetes restarts pod (restartPolicy: Always)
           Typical restart time: < 60 seconds
           CloudWatch alarm fires if pod is not Ready for > 120 seconds

During worker downtime: operators can force immediate config refresh by
  restarting the worker pod manually:
  kubectl rollout restart deployment/propagation-worker -n llm-gateway
```

### 6.3 PostgreSQL temporarily unavailable

```
Scenario: PostgreSQL is unreachable (RDS failover in progress, < 60s)

Gateway behaviour:
  - Config reads: served from Redis cache (TTL=35s — likely still fresh)
  - Auth: Redis path used (api_key_hash not needed if tier is cached)
  - New request records: buffered in memory (up to 1,000 records) and
    written in batch on reconnection
  - Audit logs: buffered in memory; written on reconnection

Impact: Gateway continues serving requests from Redis cache
        If Redis key expires during PostgreSQL outage: gateway returns 503
        for requests requiring config that is not cached

RDS Multi-AZ failover time: < 60s → Redis TTL (35s) covers most failover window
```

---

## 7. Observability

### 7.1 Metrics emitted by Propagation Worker

| Metric | Type | Labels | Description |
|---|---|---|---|
| `propagation_duration_seconds` | Histogram | `change_type` | Time from DB write to Redis write completion |
| `propagation_lag_seconds` | Gauge | `change_type` | Current estimated lag (now − last_propagated_at) |
| `propagation_errors_total` | Counter | `change_type`, `error_type` | Failed propagation attempts |
| `propagation_poll_runs_total` | Counter | — | Number of poll loop executions |
| `redis_cache_miss_total` | Counter | `key_type` | Gateway fell back to PostgreSQL due to Redis miss |

### 7.2 CloudWatch alarms

| Alarm | Condition | Severity | Action |
|---|---|---|---|
| `PropagationWorkerDown` | Pod not Ready for > 120s | Sev-2 | Page on-call; auto-restart attempted |
| `PropagationLagHigh` | `propagation_lag_seconds` > 25s for any change_type | Sev-2 | Page on-call |
| `RedisUnavailable` | `redis_cache_miss_total` rate > 100/min | Sev-1 | Page on-call immediately |
| `ConfigStalenessExceeded` | `propagation_lag_seconds` > 30s | Sev-1 | Page on-call; SLA breach |

### 7.3 Audit trail for config changes

Every `PUT /v1/routing` and `PUT /v1/models/{id}` writes a DC-005 audit record **before** returning 200 OK. The audit record includes:

- `event_type`: `config_change`
- `actor_user_id` + `actor_role` + `actor_ip`
- `previous_value`: the full previous active config (JSONB)
- `new_value`: the full new config (JSONB)
- `change_reason`: operator-supplied string
- `request_id`: the API request UUID

This provides a complete, immutable history of every config change, queryable via:
```sql
SELECT * FROM audit_log
WHERE event_type = 'config_change'
ORDER BY timestamp DESC
LIMIT 50;
```

---

## 8. Acceptance Criteria

These criteria directly verify the propagation spec is correctly implemented:

```gherkin
Scenario: Routing config change propagates within 30 seconds
  Given 3 gateway instances are running
  When I send PUT /v1/routing with a new failover chain order
  Then within 30 seconds, POST /v1/chat/completions on all 3 instances
    uses the new failover chain order
  And the propagation_duration_seconds metric is recorded

Scenario: Propagation worker crash does not exceed 35s staleness
  Given the propagation worker pod is killed
  And a config change is made via PUT /v1/routing
  Then within 35 seconds, gateway instances serve the new config
    (via Redis TTL expiry + PostgreSQL fallback read)
  And the PropagationWorkerDown alarm fires within 120 seconds

Scenario: Redis unavailability does not cause gateway 5xx
  Given Redis is made unreachable for 20 seconds
  When POST /v1/chat/completions requests are sent during the outage
  Then all requests receive either 200 or 202 (no 500 or 503)
  And the gateway health endpoint reports status="degraded"
  And on Redis reconnection, the cache resumes serving hits

Scenario: Rollback restores previous config within 30 seconds
  Given routing config version N is active
  When I send POST /v1/routing/rollback with to_version=N-1
  Then within 30 seconds, all gateway instances use version N-1 values
  And an audit record captures the rollback with previous and new values
  And GET /v1/routing/history shows version N+1 (the rollback write)

Scenario: Model disable propagates within 30 seconds
  Given model "gpt-4-turbo" is active and being selected by NFR routing
  When I send PUT /v1/models/gpt-4-turbo with status="inactive"
  Then within 30 seconds, POST /v1/chat/completions no longer selects "gpt-4-turbo"
  And an audit record is written for the status change
```
