# LLM Gateway — Sequence Diagrams

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §4, §5  
**Implements Plan B artifact:** B2  

> Eight core flows. Each diagram is self-contained and maps directly to one or more  
> RFP acceptance criteria and user stories in `LLM_Gateway_User_Stories_V1.0.md`.

---

## Flow 1 — Happy Path: NFR → Selection → Cache Miss → Provider → Response

**RFP:** §4.1, §4.3 | **User Stories:** US-1.1, US-3.1  
**Description:** The primary synchronous request path when the cache is cold.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client App
    participant GW as Gateway API
    participant AUTH as Auth Middleware
    participant RL as Rate Limiter
    participant NFR as NFR Parser
    participant SEL as Model Selection Engine
    participant CACHE as Semantic Cache Service
    participant ROUTE as Failover Router
    participant PA as Provider Adapter
    participant LLM as LLM Provider
    participant DB as PostgreSQL
    participant RED as Redis

    C->>GW: POST /v1/chat/completions<br/>(Authorization: Bearer {api_key})<br/>(X-NFR-Latency: low, X-NFR-Cost: low, X-NFR-Accuracy: standard)

    GW->>AUTH: validate(api_key)
    AUTH->>RED: SISMEMBER revoked_keys {sha256(api_key)}
    RED-->>AUTH: 0 (not revoked)
    AUTH->>RED: GET tier:{user_id}
    RED-->>AUTH: "pro"
    AUTH-->>GW: user_id, tier="pro" ✓

    GW->>RL: check_quota(user_id, tier="pro")
    RL->>RED: INCR ratelimit:{user_id}:minute
    RED-->>RL: count=47 (< 500 limit)
    RL-->>GW: allowed ✓

    GW->>NFR: parse_headers(latency=low, cost=low, accuracy=standard)
    NFR-->>GW: nfr_vector={latency:1.0, cost:1.0, accuracy:0.5}

    GW->>SEL: select_model(nfr_vector)
    SEL->>RED: GET model:registry
    RED-->>SEL: [model_list with NFR scores]
    SEL-->>GW: model="gpt-3.5-turbo", provider="openai", score=0.87

    GW->>CACHE: lookup(messages, model="gpt-3.5-turbo")
    CACHE->>RED: GET cache:meta:{prompt_hash}
    RED-->>CACHE: nil (no exact match)
    CACHE->>CACHE: embed(prompt) → 1536-dim vector
    CACHE->>CACHE: cosine_search(vector, threshold=0.95)
    CACHE-->>GW: cache_miss (similarity=0.71 < 0.95)

    GW->>ROUTE: route(model="gpt-3.5-turbo", provider="openai")
    ROUTE->>RED: HGETALL cb:openai:us-east-1
    RED-->>ROUTE: state="closed"
    ROUTE->>PA: complete(model, messages, params)
    PA->>LLM: POST /v1/chat/completions (provider format)
    LLM-->>PA: 200 OK {choices, usage}
    PA-->>ROUTE: normalised_response
    ROUTE-->>GW: response + latency_ms=1243

    GW->>CACHE: store(prompt_vector, response, model, cost)
    CACHE->>CACHE: write Qdrant point + Redis meta (TTL 7d)

    GW->>DB: INSERT INTO requests (all fields including cost_usd, latency_ms, cache_hit=false)

    GW-->>C: 200 OK<br/>{completion + metadata{cache_hit:false, model_used, cost_usd, latency_ms,...}}
```

---

## Flow 2 — Cache Hit Path

**RFP:** §4.3 | **User Stories:** US-3.1  
**Description:** A semantically similar prompt hits the cache — no LLM call made.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client App
    participant GW as Gateway API
    participant AUTH as Auth Middleware
    participant RL as Rate Limiter
    participant NFR as NFR Parser
    participant SEL as Model Selection Engine
    participant CACHE as Semantic Cache Service
    participant DB as PostgreSQL
    participant RED as Redis
    participant VDB as Qdrant

    C->>GW: POST /v1/chat/completions<br/>("Which city is the capital of France?")

    GW->>AUTH: validate(api_key)
    AUTH->>RED: SISMEMBER revoked_keys + GET tier
    RED-->>AUTH: valid, tier="basic"
    AUTH-->>GW: user_id, tier="basic" ✓

    GW->>RL: check_quota(user_id, tier="basic")
    RL->>RED: INCR ratelimit:{user_id}:minute
    RED-->>RL: count=12 (< 200 limit)
    RL-->>GW: allowed ✓

    GW->>NFR: parse_headers() → defaults (medium/medium/standard)
    GW->>SEL: select_model(nfr_vector)
    SEL->>RED: GET model:registry
    RED-->>SEL: model list
    SEL-->>GW: model="gpt-3.5-turbo"

    GW->>CACHE: lookup(messages, model="gpt-3.5-turbo")

    CACHE->>RED: GET cache:meta:{sha256("Which city is the capital of France?")}
    RED-->>CACHE: nil (no exact hash match)

    CACHE->>CACHE: embed(prompt) → vector_new
    CACHE->>VDB: cosine_search(vector_new, top=1, threshold=0.95)
    Note over VDB: Existing point: "What is the capital of France?"<br/>similarity = 0.978 ≥ 0.95 ✓
    VDB-->>CACHE: {point_id, response_payload, similarity=0.978, cost_usd=0.002, hit_count=14}

    CACHE->>RED: INCR cache:meta:{original_hash}.hit_count
    CACHE->>VDB: UPDATE payload SET hit_count=15, last_accessed_at=now()
    CACHE-->>GW: cache_hit=true, similarity=0.978, response_payload, cache_age_seconds=3402

    GW->>DB: INSERT INTO requests (cache_hit=true, similarity_score=0.978, cost_usd=0.0, latency_ms=38)

    GW-->>C: 200 OK<br/>{completion + metadata{cache_hit:true, similarity_score:0.978,<br/>cache_age_seconds:3402, cost_usd:0.0, latency_ms:38}}

    Note over C,GW: Total latency ~38ms. Zero LLM cost incurred.
```

---

## Flow 3 — Rate Limit → Queue → Consumer → Provider → Completion

**RFP:** §4.4, §4.5 | **User Stories:** US-4.1, US-4.2, US-4.3  
**Description:** A request exceeds the per-minute limit, is enqueued in RabbitMQ, processed by a consumer worker, and the client polls for the result.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client App
    participant GW as Gateway API
    participant RL as Rate Limiter
    participant RED as Redis
    participant RMQ as RabbitMQ
    participant CONS as Consumer Worker
    participant PA as Provider Adapter
    participant LLM as LLM Provider
    participant DB as PostgreSQL

    C->>GW: POST /v1/chat/completions<br/>(101st request this minute, limit=100)<br/>(Idempotency-Key: key-abc)

    GW->>RL: check_quota(user_id, tier="basic")
    RL->>RED: INCR ratelimit:{user_id}:minute → 101
    RED-->>RL: 101 > 100 limit
    RL->>RED: SETNX idempotency:key-abc {queue_id=uuid-789} TTL=300s
    RED-->>RL: OK (new idempotency entry)
    RL-->>GW: rate_limited → enqueue

    GW->>RMQ: publish(queue=llm.queue.basic, priority=5,<br/>message={queue_id, payload, tier, ttl=30s})
    RMQ-->>GW: ack

    GW->>DB: INSERT INTO requests (status="queued", queue_id=uuid-789)
    GW-->>C: 202 Accepted<br/>{queue_id:"uuid-789", status:"queued",<br/>status_url:"/v1/queue/uuid-789/status",<br/>retry_after_seconds:8, expires_at: now+30s}

    Note over C: Client waits retry_after_seconds, then polls

    C->>GW: GET /v1/queue/uuid-789/status
    GW->>RED: HGETALL queue:job:uuid-789
    RED-->>GW: {status:"queued", tier:"basic", ...}
    GW-->>C: 200 {status:"queued", ...}

    Note over RMQ,CONS: KEDA monitors queue depth, consumers auto-scale

    RMQ->>CONS: deliver message (AMQP basic.deliver)
    CONS->>RED: HSET queue:job:uuid-789 status="processing" processing_started_at=now()

    CONS->>RED: GET cache:meta:{prompt_hash}
    RED-->>CONS: nil (cache miss — re-check in consumer)

    CONS->>PA: complete(model, messages)
    PA->>LLM: POST /v1/chat/completions
    LLM-->>PA: 200 OK {choices, usage}
    PA-->>CONS: normalised_response

    CONS->>RED: HSET queue:job:uuid-789 status="completed" completed_at=now() result={...}
    CONS->>DB: UPDATE requests SET status="success", completed_at, model_used, cost_usd, latency_ms
    CONS->>RMQ: basic.ack (message removed from queue)

    C->>GW: GET /v1/queue/uuid-789/status
    GW->>RED: HGETALL queue:job:uuid-789
    RED-->>GW: {status:"completed", result:{...}}
    GW-->>C: 200 {status:"completed", result:{full completion response}}

    Note over C,GW: Status record retained 24h then auto-expired from Redis
```

---

## Flow 4 — Failover Chain Traversal (All 4 Levels)

**RFP:** §4.2 | **User Stories:** US-2.1, US-2.2  
**Description:** Primary provider fails; gateway traverses all 4 failover levels before succeeding at level 3.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client App
    participant GW as Gateway API
    participant ROUTE as Failover Router
    participant CB as Circuit Breaker (Redis)
    participant PA1 as Adapter: OpenAI (Primary)
    participant PA2 as Adapter: Azure OpenAI (Level 1)
    participant PA3 as Adapter: OpenAI EU (Level 2)
    participant PA4 as Adapter: GPT-4 (Level 3)
    participant LLM3 as GPT-4 @ OpenAI
    participant DB as PostgreSQL

    C->>GW: POST /v1/chat/completions (model=gpt-4-turbo)
    GW->>ROUTE: route(model=gpt-4-turbo, provider=openai)

    Note over ROUTE,CB: Level 0 — Primary attempt
    ROUTE->>CB: HGETALL cb:openai:us-east-1 → state="closed"
    ROUTE->>PA1: complete(gpt-4-turbo @ openai-us)
    PA1--xROUTE: timeout after 450ms

    ROUTE->>CB: record_failure(openai:us-east-1) → failures=1
    Note over ROUTE: failures < threshold(5) → circuit stays closed

    Note over ROUTE: Level 1 — Same model, different provider
    ROUTE->>CB: HGETALL cb:azure-openai:us-east-1 → state="closed"
    ROUTE->>PA2: complete(gpt-4-turbo @ azure-openai)
    PA2--xROUTE: 503 Service Unavailable

    ROUTE->>CB: record_failure(azure-openai:us-east-1) → failures=1

    Note over ROUTE: Level 2 — Same model, different region
    ROUTE->>CB: HGETALL cb:openai:eu-west-1 → state="closed"
    ROUTE->>PA3: complete(gpt-4-turbo @ openai-eu)
    PA3--xROUTE: 429 Too Many Requests (provider rate limit)

    ROUTE->>CB: record_failure(openai:eu-west-1) → failures=1

    Note over ROUTE: Level 3 — Same family, different model
    ROUTE->>CB: HGETALL cb:openai:us-east-1 (gpt-4) → state="closed"
    ROUTE->>PA4: complete(gpt-4 @ openai)
    PA4->>LLM3: POST /v1/chat/completions
    LLM3-->>PA4: 200 OK
    PA4-->>ROUTE: normalised_response

    ROUTE-->>GW: response, failover_attempts=3,<br/>failover_chain=[{level:1,model:gpt-4-turbo,provider:openai,reason:timeout},<br/>{level:2,model:gpt-4-turbo,provider:azure-openai,reason:5xx},<br/>{level:3,model:gpt-4-turbo,provider:openai-eu,reason:429}]

    GW->>DB: INSERT requests (status=success, model_used=gpt-4,<br/>failover_attempts=3, failover_chain=[...])

    GW-->>C: 200 OK<br/>{completion + metadata{failover_attempts:3,<br/>selected_model:"gpt-4", selected_provider:"openai"}}

    Note over C,GW: Total elapsed time < 500ms (450ms primary timeout + <50ms failover overhead)
```

---

## Flow 5 — Config Change Propagation Path

**RFP:** §4.5, §4.6, §5.6 (< 30s propagation) | **User Stories:** US-6.2  
**Description:** An operator updates the routing config via the Config UI; the change propagates to all gateway instances within 30 seconds.

```mermaid
sequenceDiagram
    autonumber
    participant OP as Operator (Admin UI)
    participant CFGAPI as Config API
    participant DB as PostgreSQL
    participant PROP as Propagation Worker
    participant RED as Redis
    participant GW1 as Gateway Instance 1
    participant GW2 as Gateway Instance 2
    participant AUD as Audit Log (PostgreSQL)

    OP->>CFGAPI: PUT /v1/routing<br/>{failover_chain: [...new order...],<br/>similarity_threshold: 0.93,<br/>change_reason: "Azure latency degraded"}

    CFGAPI->>CFGAPI: validate(request body)
    CFGAPI->>DB: BEGIN TRANSACTION
    CFGAPI->>DB: UPDATE routing_config SET is_active=false WHERE is_active=true
    CFGAPI->>DB: INSERT routing_config (new config, is_active=true, version=N+1)
    CFGAPI->>AUD: INSERT audit_log (event_type=config_change,<br/>actor_user_id, previous_value, new_value, change_reason)
    CFGAPI->>DB: COMMIT

    CFGAPI->>RED: PUBLISH config:updates "routing_config_changed:{version=N+1}"
    CFGAPI-->>OP: 200 OK {updated:true, propagated_at: now(), audit_id: uuid}

    Note over PROP: Propagation Worker subscribes to config:updates channel

    RED-->>PROP: MESSAGE "routing_config_changed:{version=N+1}"
    PROP->>DB: SELECT * FROM routing_config WHERE is_active=true
    DB-->>PROP: new active config (version N+1)
    PROP->>RED: SET routing:active {serialised config} EX 35
    PROP->>RED: SET model:registry {model list} EX 35

    Note over GW1,GW2: Each gateway instance polls Redis on every request<br/>TTL=35s ensures max staleness < 35s from propagation

    GW1->>RED: GET routing:active
    RED-->>GW1: new config (version N+1)
    Note over GW1: GW1 now uses new failover chain and threshold=0.93

    GW2->>RED: GET routing:active
    RED-->>GW2: new config (version N+1)
    Note over GW2: GW2 now uses new failover chain and threshold=0.93

    Note over OP,GW2: Total propagation time: DB write + Redis publish + worker fetch + Redis SET<br/>= typically 2–5s, worst case bounded by 30s Redis poll interval
```

---

## Flow 6 — API Key Rotation (Zero-Downtime)

**RFP:** §5.5 | **User Stories:** US-6.3  
**Description:** An admin rotates a user's API key. The old key remains valid during a grace period; no gateway restart is required.

```mermaid
sequenceDiagram
    autonumber
    participant OP as Operator (Admin UI)
    participant CFGAPI as Config API
    participant DB as PostgreSQL
    participant RED as Redis
    participant AUD as Audit Log
    participant C as Client App (using old key)
    participant GW as Gateway API

    Note over C: Client using old key "llmgw_pr_OLD..." (hash: SHA256_OLD)

    OP->>CFGAPI: POST /v1/users/user-123/api-key/rotate<br/>{grace_period_minutes: 60, new_expires_days: 365}

    CFGAPI->>CFGAPI: generate new key "llmgw_pr_NEW..." (32 random bytes)
    CFGAPI->>CFGAPI: SHA256_NEW = sha256("llmgw_pr_NEW...")

    CFGAPI->>DB: BEGIN TRANSACTION
    CFGAPI->>DB: UPDATE users SET api_key_hash=SHA256_NEW,<br/>api_key_expires_at=now()+365d WHERE user_id="user-123"
    CFGAPI->>AUD: INSERT audit_log (event_type=api_key_rotated, actor, user_id)
    CFGAPI->>DB: COMMIT

    CFGAPI->>RED: SADD active_keys:user-123 SHA256_OLD EX grace_period_secs(3600)
    Note over RED: Both SHA256_OLD and SHA256_NEW are now valid<br/>Old key grace period: 60 minutes

    CFGAPI-->>OP: 200 OK {new_api_key:"llmgw_pr_NEW..." (shown once only),<br/>previous_key_revokes_at: now()+60min}

    Note over C: Client continues using old key during grace period

    C->>GW: POST /v1/chat/completions (Authorization: Bearer llmgw_pr_OLD...)
    GW->>RED: SISMEMBER revoked_keys SHA256_OLD → 0 (not revoked)
    GW->>RED: SISMEMBER active_keys:user-123 SHA256_OLD → 1 (grace period active)
    GW-->>C: 200 OK (old key still accepted)

    Note over RED: Grace period expires after 60 minutes

    RED->>RED: TTL expires → SADD active_keys:user-123 entry removed
    CFGAPI->>RED: SADD revoked_keys SHA256_OLD (no TTL — permanent revocation)

    C->>GW: POST /v1/chat/completions (Authorization: Bearer llmgw_pr_OLD...)
    GW->>RED: SISMEMBER revoked_keys SHA256_OLD → 1 (revoked)
    GW-->>C: 401 Unauthorized {error.code: "api_key_revoked"}

    Note over C: Client must now use new key "llmgw_pr_NEW..."
    Note over GW: No gateway restart required at any step
```

---

## Flow 7 — Analytics Dashboard Metrics Query

**RFP:** §4.7 | **User Stories:** US-7.1  
**Description:** The analytics dashboard fetches KPI metrics — aggregated from DC-001 and returned within the 5-second refresh window.

```mermaid
sequenceDiagram
    autonumber
    participant UI as Analytics Dashboard (React)
    participant ANAPI as Analytics API
    participant AUTH as JWT Auth Middleware
    participant DB as PostgreSQL
    participant RED as Redis

    Note over UI: Dashboard initialises, sets 5-second polling interval

    UI->>ANAPI: GET /v1/analytics/metrics?window=24h<br/>(Authorization: Bearer {jwt_token})

    ANAPI->>AUTH: verify_jwt(token)
    AUTH->>AUTH: validate RS256 signature + expiry + role claim
    AUTH-->>ANAPI: role="read-only" ✓

    ANAPI->>RED: GET analytics:cache:24h:{checksum}
    RED-->>ANAPI: nil (cache miss or stale)

    ANAPI->>DB: SELECT<br/>  COUNT(*) AS total_requests,<br/>  AVG(cache_hit::int)*100 AS cache_hit_rate_percent,<br/>  PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95_latency_ms,<br/>  SUM(cost_usd) AS estimated_cost_usd,<br/>  SUM(CASE WHEN cache_hit THEN cost_usd_baseline ELSE 0 END) AS estimated_savings_usd,<br/>  COUNT(CASE WHEN status='error' THEN 1 END)*100.0/COUNT(*) AS error_rate_percent<br/>FROM requests<br/>WHERE requested_at >= now() - INTERVAL '24 hours'

    DB-->>ANAPI: aggregated KPI row

    ANAPI->>DB: SELECT model_used, provider_used,<br/>  COUNT(*) AS request_count,<br/>  COUNT(*)*100.0/total AS percent<br/>FROM requests WHERE requested_at >= now()-'24h'<br/>GROUP BY model_used, provider_used ORDER BY request_count DESC

    DB-->>ANAPI: model_distribution[]

    ANAPI->>DB: SELECT date_trunc('minute', requested_at) AS ts,<br/>  COUNT(*) AS requests,<br/>  PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95<br/>FROM requests WHERE requested_at >= now()-'24h'<br/>GROUP BY ts ORDER BY ts

    DB-->>ANAPI: time_series[]

    ANAPI->>RED: SET analytics:cache:24h:{checksum} {result} EX 5
    ANAPI-->>UI: 200 OK {kpis, model_distribution, time_series}

    UI->>UI: render KPI cards + charts
    Note over UI: After 5 seconds, repeat cycle

    Note over ANAPI,DB: Total query time target: < 2s for 24h window<br/>Satisfied by monthly partitioning + composite indexes on requests table
```

---

## Flow 8 — Analytics Chat: NL → SQL → LLM → Response

**RFP:** §4.8 | **User Stories:** US-8.1, US-8.2  
**Description:** A business analyst asks a natural language question; the system classifies intent, generates SQL, validates it, executes it, and formats the response — all within 3 seconds.

```mermaid
sequenceDiagram
    autonumber
    participant UA as Analyst (Chat UI)
    participant ANAPI as Analytics API
    participant NLU as Intent Classifier
    participant SQLGEN as SQL Generator (LLM)
    participant VALID as SQL Validator
    participant DB as PostgreSQL
    participant FMT as Response Formatter (LLM)
    participant RED as Redis

    UA->>ANAPI: POST /v1/analytics/chat<br/>{question: "Which model had lowest avg latency last week?",<br/>session_id: "sess-abc", conversation_history: [...]}

    ANAPI->>RED: GET session:context:sess-abc
    RED-->>ANAPI: prior conversation history (if any)

    ANAPI->>NLU: classify(question + history)
    NLU-->>ANAPI: query_intent="latency_comparison",<br/>entities={metric:"avg_latency", window:"last_week"},<br/>confidence=0.94

    ANAPI->>SQLGEN: generate_sql(intent, entities, schema_context)
    Note over SQLGEN: Schema context = DC-001 column names only<br/>(no data values passed to SQL generator)
    SQLGEN-->>ANAPI: raw_sql="SELECT model_used, AVG(latency_ms) AS avg_latency<br/>FROM requests<br/>WHERE requested_at >= now() - INTERVAL '7 days'<br/>GROUP BY model_used ORDER BY avg_latency ASC LIMIT 10"

    ANAPI->>VALID: validate_sql(raw_sql)
    Note over VALID: Checks: SELECT only (no INSERT/UPDATE/DELETE/DROP)<br/>Table in allowlist: {requests, models, users}<br/>Columns in allowlist for each table<br/>No subqueries referencing system tables
    VALID-->>ANAPI: valid=true, safe_sql=raw_sql

    ANAPI->>DB: EXECUTE safe_sql (read-only connection, statement_timeout=5s)
    DB-->>ANAPI: [{model_used:"claude-3-haiku", avg_latency:312},<br/>{model_used:"gpt-3.5-turbo", avg_latency:389}, ...]

    ANAPI->>FMT: format_response(question, data, intent)
    FMT-->>ANAPI: answer="Claude 3 Haiku had the lowest average latency at 312ms last week.",<br/>chart={type:"bar", x_axis:"model_used", y_axis:"avg_latency", title:"..."}

    ANAPI->>RED: SETEX session:context:sess-abc 3600 {updated history with this turn}

    ANAPI-->>UA: 200 OK<br/>{session_id, answer, sql_used, data, chart,<br/>query_intent:"latency_comparison", confidence:0.94, latency_ms:1840}

    UA->>UA: render answer text + bar chart

    Note over UA,ANAPI: Total latency target: < 3s P95<br/>NLU ~50ms, SQL gen ~800ms, DB query ~200ms, formatting ~700ms = ~1750ms typical

    Note over UA: Follow-up turn (multi-turn context)
    UA->>ANAPI: POST /v1/analytics/chat<br/>{question: "Now filter that to Pro tier only",<br/>session_id: "sess-abc", conversation_history: [prior turn]}

    ANAPI->>RED: GET session:context:sess-abc
    RED-->>ANAPI: prior context (latency_comparison, last_week, all tiers)

    ANAPI->>NLU: classify(question + history)
    NLU-->>ANAPI: intent="latency_comparison",<br/>entities={metric:"avg_latency", window:"last_week", tier_filter:"pro"},<br/>confidence=0.91

    ANAPI->>SQLGEN: generate_sql(intent, entities + tier_filter, schema)
    SQLGEN-->>ANAPI: sql="... WHERE requested_at >= now()-'7d'<br/>AND tier_at_request='pro'<br/>GROUP BY model_used ORDER BY avg_latency ASC"

    ANAPI->>VALID: validate_sql(sql) → valid
    ANAPI->>DB: EXECUTE sql
    DB-->>ANAPI: filtered results (Pro tier only)
    ANAPI->>FMT: format_response(...)
    FMT-->>ANAPI: answer + chart (filtered)
    ANAPI-->>UA: 200 OK {answer, data (Pro tier), chart}
```

---

## Diagram Index

| Flow | Title | RFP Section | User Story |
|---|---|---|---|
| 1 | Happy Path: NFR → Selection → Cache Miss → Provider | §4.1, §4.3 | US-1.1, US-3.1 |
| 2 | Cache Hit Path | §4.3 | US-3.1 |
| 3 | Rate Limit → Queue → Consumer → Provider | §4.4, §4.5 | US-4.1, US-4.2, US-4.3 |
| 4 | Failover Chain Traversal (All 4 Levels) | §4.2 | US-2.1, US-2.2 |
| 5 | Config Change Propagation Path | §4.5, §4.6, §5.6 | US-6.2 |
| 6 | API Key Rotation (Zero-Downtime) | §5.5 | US-6.3 |
| 7 | Analytics Dashboard Metrics Query | §4.7 | US-7.1 |
| 8 | Analytics Chat: NL → SQL → LLM → Response | §4.8 | US-8.1, US-8.2 |
