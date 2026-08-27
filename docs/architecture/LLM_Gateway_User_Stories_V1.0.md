# LLM Gateway — User Stories

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §4  
**Implements Plan B artifact:** B1  
**Coverage:** All 8 RFP capabilities — §4.1 through §4.8  

> Each story follows the format: **As a** [role] **I want** [goal] **so that** [benefit].  
> Acceptance criteria are written in Gherkin (`Given / When / Then`).  
> Edge cases are listed after the main AC for each capability.

---

## Capability 1 — NFR-Based Model Auto-Selection (§4.1)

### US-1.1 — Submit a request with NFR preferences

**As a** client application developer  
**I want** to submit a chat completion request with latency, cost, and accuracy preferences via HTTP headers  
**So that** the gateway automatically selects the optimal LLM model without me hard-coding provider logic

**Acceptance Criteria:**

```gherkin
Scenario: Request with explicit NFR headers routes to optimal model
  Given I have a valid API key with "pro" tier
  And the model registry contains at least 3 active models with different NFR scores
  When I send POST /v1/chat/completions
    With header X-NFR-Latency: low
    With header X-NFR-Cost: low
    With header X-NFR-Accuracy: standard
  Then the response status is 200
  And response.metadata.selected_reason is "nfr_weighted_score"
  And response.metadata.model_used is the model with the highest weighted NFR score
    (latency 30%, cost 40%, accuracy 30%)
  And response.metadata.cost_usd is present and > 0
  And response.metadata.latency_ms is present and > 0

Scenario: Request with missing NFR headers uses defaults
  Given I have a valid API key
  When I send POST /v1/chat/completions with no NFR headers
  Then the gateway treats X-NFR-Latency as "medium"
  And X-NFR-Cost as "medium"
  And X-NFR-Accuracy as "standard"
  And the response status is 200
  And response.metadata.selected_reason is "nfr_weighted_score"

Scenario: Response always includes full metadata block
  Given any successful completion request
  When the gateway returns 200
  Then response.metadata contains:
    | Field              | Type    | Nullable |
    | model_used         | string  | No       |
    | provider_used      | string  | No       |
    | selected_reason    | string  | No       |
    | latency_ms         | integer | No       |
    | gateway_overhead_ms| integer | No       |
    | cost_usd           | decimal | No       |
    | cache_hit          | boolean | No       |
    | failover_attempts  | integer | No       |
    | nfr_latency        | string  | No       |
    | nfr_cost           | string  | No       |
    | nfr_accuracy       | string  | No       |
```

**Edge Cases:**

```gherkin
Scenario: Invalid NFR header value is rejected
  When I send X-NFR-Latency: ultra
  Then the response status is 400
  And error.code is "invalid_nfr_header"
  And error.message names the invalid header and lists allowed values

Scenario: All models inactive — no selection possible
  Given the model registry has no active models
  When I send POST /v1/chat/completions
  Then the response status is 503
  And error.code is "service_unavailable"
  And error.message is "No active models available"

Scenario: Model selection completes within 10ms
  Given the model registry is loaded in Redis
  When POST /v1/chat/completions is received
  Then the OTel span "model_selection" duration is < 10ms at P95
```

---

### US-1.2 — Prefer a specific model via hint header

**As a** client application developer  
**I want** to hint a preferred model via `X-Model-Preference`  
**So that** I can guide routing for latency-sensitive workloads while still benefiting from failover

```gherkin
Scenario: Preferred model available and policy-permitted
  Given model "gpt-4-turbo" is active and permitted for the caller's tier
  When I send POST /v1/chat/completions
    With header X-Model-Preference: gpt-4-turbo
  Then response.metadata.model_used is "gpt-4-turbo"
  And response.metadata.selected_reason is "model_preference"

Scenario: Preferred model unavailable — falls back to NFR selection
  Given model "gpt-4-turbo" is inactive
  When I send POST /v1/chat/completions
    With header X-Model-Preference: gpt-4-turbo
  Then the gateway falls back to NFR-weighted selection
  And response.metadata.selected_reason is "nfr_weighted_score"
  And the response status is 200 (no error surfaced to client)
```

---

## Capability 2 — Intelligent Failover Routing (§4.2)

### US-2.1 — Automatic failover on primary provider failure

**As a** platform operator  
**I want** the gateway to automatically fail over to an alternative provider within 500ms  
**So that** clients never receive an error when a single provider is unavailable

```gherkin
Scenario: Primary provider times out — failover within 500ms
  Given the failover chain is configured with 4 levels
  And level 1 is "same model, different provider"
  When the primary provider does not respond within 450ms
  Then the gateway attempts level-1 failover
  And the total elapsed time from request receipt to response is < 500ms
  And the response status is 200
  And response.metadata.failover_attempts is 1
  And response.metadata.failover_chain contains one entry
    With failure_reason "timeout"

Scenario: Primary and level-1 fail — level-2 failover succeeds
  Given levels 1 and 2 of the failover chain are configured
  When both primary and level-1 providers return 5xx errors
  Then the gateway attempts level-2 failover
  And the response status is 200
  And response.metadata.failover_attempts is 2

Scenario: All failover levels exhausted
  Given all providers in the failover chain return errors
  When POST /v1/chat/completions is received
  Then the response status is 502
  And error.code is "provider_error"
  And error.details.failed_providers lists all attempted providers
```

### US-2.2 — Circuit breaker isolates a failing provider

**As a** platform operator  
**I want** the gateway to open a circuit breaker after repeated provider failures  
**So that** downstream providers are not hammered during an outage

```gherkin
Scenario: Circuit opens after threshold failures
  Given the circuit breaker failure_threshold is 5
  When provider "openai" returns 5xx errors on 5 consecutive requests
  Then the circuit breaker state for "openai" transitions to "open"
  And subsequent requests do not attempt "openai"
  And requests are routed directly to level-1 failover

Scenario: Circuit half-opens after cooldown period
  Given the circuit breaker for "openai" is "open"
  And the cooldown_seconds has elapsed
  When the next request arrives
  Then the circuit breaker state transitions to "half_open"
  And 1 canary request is forwarded to "openai"

Scenario: Canary succeeds — circuit closes
  Given the circuit breaker for "openai" is "half_open"
  When the canary request to "openai" succeeds
  Then the circuit breaker state transitions to "closed"
  And all subsequent requests may route to "openai"

Scenario: Canary fails — circuit re-opens
  Given the circuit breaker for "openai" is "half_open"
  When the canary request to "openai" fails
  Then the circuit breaker state returns to "open"
  And the cooldown timer resets
```

### US-2.3 — Simulate provider failure for testing

**As a** platform operator  
**I want** to trigger a simulated provider failure via the admin API  
**So that** I can verify failover behaviour in staging without affecting live traffic

```gherkin
Scenario: Simulate timeout on a provider
  Given I am authenticated as "admin"
  When I send POST /v1/admin/simulate-failure
    With body { "target_type": "provider", "target": "openai",
                "failure_mode": "timeout", "duration_seconds": 120 }
  Then the response status is 200
  And response.simulation_id is a UUID
  And subsequent requests to the gateway do not route to "openai"
  And traffic to all other providers is unaffected

Scenario: Cancel an active simulation
  Given an active simulation with simulation_id "abc-123"
  When I send DELETE /v1/admin/simulate-failure/abc-123
  Then the response status is 200
  And the gateway immediately resumes routing to the simulated provider
```

---

## Capability 3 — Semantic Caching (§4.3)

### US-3.1 — Cache hit returns stored response

**As a** client application developer  
**I want** semantically similar prompts to receive cached responses  
**So that** repeated or near-identical queries are answered instantly at zero provider cost

```gherkin
Scenario: Identical prompt returns cache hit
  Given a previous request with prompt "What is the capital of France?" was cached
  When I send POST /v1/chat/completions
    With body { "messages": [{ "role": "user", "content": "What is the capital of France?" }] }
  Then the response status is 200
  And response.metadata.cache_hit is true
  And response.metadata.similarity_score is 1.0
  And response.metadata.cache_age_seconds is > 0
  And response.metadata.cost_usd is 0.0
  And response.metadata.latency_ms is < 500

Scenario: Semantically similar prompt returns cache hit
  Given a cached response exists for "What is the capital of France?"
  And the similarity threshold is 0.95
  When I send POST /v1/chat/completions
    With body { "messages": [{ "role": "user", "content": "Which city is the capital of France?" }] }
  Then response.metadata.cache_hit is true
  And response.metadata.similarity_score is >= 0.95

Scenario: Semantically different prompt is a cache miss
  Given a cached response exists for "What is the capital of France?"
  When I send a prompt about Python programming
  Then response.metadata.cache_hit is false
  And response.metadata.similarity_score is null
  And the request is forwarded to the LLM provider
```

### US-3.2 — Cache threshold is configurable at runtime

**As a** platform operator  
**I want** to adjust the similarity threshold via the Config UI without restarting the gateway  
**So that** I can tune false-positive rates for different use cases

```gherkin
Scenario: Threshold change propagates within 30 seconds
  Given the current similarity threshold is 0.95
  When I update the threshold to 0.90 via PUT /v1/routing
  Then within 30 seconds all gateway instances use the new threshold
  And a request with similarity score 0.92 returns a cache hit (was a miss before)

Scenario: Cache stats reflect current effectiveness
  When I send GET /v1/cache/stats
  Then the response includes hit_rate_percent, miss_rate_percent,
    total_entries, estimated_cost_savings_usd, and avoided_llm_calls
  And all values are accurate within 60 seconds of the last request
```

**Edge Cases:**

```gherkin
Scenario: Cache lookup completes within 50ms at P95
  Given the semantic cache contains 10,000+ entries
  When POST /v1/chat/completions is received
  Then OTel span "cache_lookup" duration is < 50ms at P95

Scenario: False positive rate remains below 0.1%
  Given a test corpus of 1,000 semantically dissimilar prompt pairs
  When each pair is evaluated against the cache at threshold 0.95
  Then fewer than 1 pair (< 0.1%) produces a false cache hit

Scenario: Admin invalidates cache entries by pattern
  Given I am authenticated as "admin"
  When I send DELETE /v1/cache
    With body { "invalidation_type": "pattern", "pattern": "What is*",
                "reason": "stale geography data" }
  Then all matching cache entries are removed
  And the response includes the count of invalidated entries
  And an audit record is written with the operator identity and reason
```

---

## Capability 4 — Request Queuing & 429 Prevention (§4.4)

### US-4.1 — Requests over rate limit are queued, not rejected

**As a** client application developer  
**I want** requests that exceed the rate limit to be queued automatically  
**So that** my application never receives a 429 error due to momentary traffic spikes

```gherkin
Scenario: Rate-limited request receives 202 Queued
  Given my API key has a per-minute limit of 100 requests
  And I have already sent 100 requests in the current minute
  When I send the 101st POST /v1/chat/completions
  Then the response status is 202
  And response.queue_id is a UUID
  And response.status is "queued"
  And response.status_url is "/v1/queue/{queue_id}/status"
  And response.retry_after_seconds is an integer > 0
  And response.expires_at is approximately 30 seconds in the future

Scenario: Client polls queue status — transitions to completed
  Given a request has been queued with queue_id "abc-123"
  When I send GET /v1/queue/abc-123/status
  Then the response includes status and the current state
  When the consumer processes the request
  And I poll again after retry_after_seconds
  Then response.status is "completed"
  And response.result contains the full completion response

Scenario: Zero 429 errors under 2x tier rate limit burst
  Given my tier limit is 100 requests/min
  When I send 200 requests in one minute
  Then zero responses have status 429
  And all requests either return 200 or 202
```

### US-4.2 — Priority ordering across tiers

**As a** platform operator  
**I want** Enterprise and Pro tier requests to be processed before Basic and Free  
**So that** high-value customers receive preferential treatment under load

```gherkin
Scenario: Enterprise requests processed before Free under concurrent load
  Given the queue contains 50 Free requests and 10 Enterprise requests
  When the consumer pool processes the queue
  Then all 10 Enterprise requests are completed before any Free requests
  And the processing order is recorded in the request records

Scenario: Dead-letter on TTL expiry
  Given a queued request has a TTL of 30 seconds
  And no consumer processes the request within 30 seconds
  Then the request status transitions to "dead_lettered"
  And a CloudWatch alarm fires within 60 seconds of the transition
  And the dead-letter record is retained for 7 days for replay
```

### US-4.3 — Consumer auto-scales under queue depth pressure

**As a** platform operator  
**I want** the consumer worker pool to auto-scale when queue depth exceeds threshold  
**So that** queued requests are drained quickly during traffic spikes

```gherkin
Scenario: New consumer pod starts within 60 seconds of threshold breach
  Given the KEDA threshold is 100 messages
  When queue depth rises above 100
  Then a new consumer pod is scheduled within 60 seconds
  And the queue begins draining at increased throughput

Scenario: Idempotent re-submission returns the same queue_id
  Given a request was submitted with Idempotency-Key "key-abc"
  And the request is in "queued" state
  When the same POST /v1/chat/completions is sent again
    With header Idempotency-Key: key-abc
  Then the response status is 202
  And response.queue_id is the same UUID as the original submission
  And no duplicate job is created in the queue
```

---

## Capability 5 — Tier-Based Throttling (§4.5)

### US-5.1 — Per-tier rate limits are enforced accurately

**As a** platform operator  
**I want** each API key to be rate-limited according to its assigned tier  
**So that** Free and Basic users cannot consume capacity reserved for Pro and Enterprise

```gherkin
Scenario: Requests within limit are accepted
  Given a "basic" tier API key with limit 200 requests/min
  When I send 200 requests in one minute
  Then all 200 responses have status 200 or 202 (queued)
  And no response has status 429

Scenario: Daily quota exhaustion returns 429
  Given a "free" tier API key with daily limit 1,000 requests
  And 1,000 requests have already been made today
  When I send the 1,001st request
  Then the response status is 429
  And error.code is "quota_exceeded"
  And response header Retry-After contains the seconds until midnight UTC

Scenario: Rate limit headers present on every response
  Given any authenticated request
  When the gateway returns any response
  Then the response includes:
    | Header                  | Description                        |
    | X-RateLimit-Limit       | Per-minute limit for the tier      |
    | X-RateLimit-Remaining   | Remaining requests this minute     |
    | X-RateLimit-Reset       | Unix timestamp of window reset     |
```

### US-5.2 — Tier change propagates within 30 seconds

**As a** platform operator  
**I want** a user's tier change to take effect across all gateway instances within 30 seconds  
**So that** upgrades are immediately effective without requiring the client to re-authenticate

```gherkin
Scenario: Tier upgrade propagates to rate limiter
  Given user "user-123" is on "basic" tier (limit: 200/min)
  When I send PUT /v1/users/user-123/tier
    With body { "tier": "pro", "change_reason": "customer upgrade" }
  Then the response status is 200
  And within 30 seconds, user-123's requests are evaluated against Pro limits (500/min)
  And an audit record is written with the previous and new tier values

Scenario: Quota notification at 80% and 100%
  Given a "basic" tier API key with daily limit 1,000 requests
  When request 800 is processed (80% of daily limit)
  Then a notification is sent to the registered contact_email within 60 seconds
  And the notification includes daily_limit, daily_used, daily_remaining, and daily_reset_at
  When request 1,000 is processed (100% of daily limit)
  Then a second notification is sent confirming quota exhaustion
```

**Edge Cases:**

```gherkin
Scenario: Burst allowance above per-minute limit
  Given a "basic" tier API key with limit 200/min and burst allowance +50
  When I send 250 requests in one minute
  Then all 250 requests succeed (200 or 202)
  And the 251st request is queued or returns 429 quota_exceeded

Scenario: Concurrent rate limit enforcement is race-condition-free
  Given 10 concurrent clients share the same "free" tier API key
  And the per-minute limit is 60 requests
  When all 10 clients send 10 requests simultaneously
  Then exactly 60 requests are accepted and no more
  And the total accepted count across all clients equals 60
  And zero incorrect decisions are made
```

---

## Capability 6 — Routing Configuration UI (§4.6)

### US-6.1 — Operator manages model catalogue

**As a** platform operator  
**I want** to view all registered models, their capabilities and costs, and enable/disable them  
**So that** I can respond to provider outages or cost changes without a deployment

```gherkin
Scenario: Disable a model via API
  Given model "gpt-4-turbo" is currently active
  When I send PUT /v1/models/gpt-4-turbo
    With body { "status": "inactive" }
    Authenticated as "admin"
  Then the response status is 200
  And within 30 seconds, POST /v1/chat/completions no longer routes to "gpt-4-turbo"
  And an audit record is written for the status change

Scenario: Update model cost and NFR scores
  Given model "claude-3-sonnet" exists in the registry
  When I send PUT /v1/models/claude-3-sonnet
    With body { "cost_per_1k_input_tokens_usd": 0.008,
                "nfr_scores": { "latency": 0.80, "cost": 0.70, "accuracy": 0.90 } }
  Then the response status is 200
  And subsequent NFR-weighted selection uses the new scores
  And the change propagates within 30 seconds
```

### US-6.2 — Operator reconfigures failover chain

**As a** platform operator  
**I want** to reorder the failover chain via the Config UI  
**So that** I can respond to provider SLA changes without a code deployment

```gherkin
Scenario: Failover chain reorder takes effect within 30 seconds
  Given the current failover chain prioritises Azure OpenAI at level 1
  When I send PUT /v1/routing
    With an updated failover_chain moving Anthropic to level 1
    With change_reason "Azure latency degraded"
  Then the response includes propagated_at and propagation_lag_seconds
  And within 30 seconds, a simulated primary failure routes to Anthropic first
  And an audit record captures the previous and new failover chain

Scenario: Read-only user cannot modify routing
  Given I am authenticated as "read-only"
  When I send PUT /v1/routing
  Then the response status is 403
  And error.code is "forbidden"
```

### US-6.3 — Operator manages users and API keys

**As a** platform operator  
**I want** to create users, assign tiers, and rotate or revoke API keys  
**So that** I can onboard and offboard clients without any downtime or code changes

```gherkin
Scenario: Create a new user and receive an API key
  Given I am authenticated as "admin"
  When I send POST /v1/users
    With body { "display_name": "Acme Corp", "tier": "pro",
                "contact_email": "ops@acme.com", "api_key_expires_days": 365 }
  Then the response status is 201
  And response.api_key starts with "llmgw_pr_"
  And response.api_key is 58 characters long
  And the API key is not stored in plaintext in the database

Scenario: Rotate API key with grace period
  Given user "user-456" has an active API key
  When I send POST /v1/users/user-456/api-key/rotate
    With body { "grace_period_minutes": 60 }
  Then the response status is 200
  And response.new_api_key is present (shown once only)
  And the old key continues to work for 60 minutes
  And after 60 minutes, the old key returns 401 api_key_revoked

Scenario: Immediately revoke an API key
  Given user "user-789" has an active API key
  When I send DELETE /v1/users/user-789/api-key
  Then the response status is 200
  And the next request with the old key returns 401 api_key_revoked
  And no gateway restart is required
  And an audit record is written immediately

Scenario: Per-user usage panel is accurate within 30 seconds
  Given user "user-123" has made 100 requests in the last hour
  When I view the usage panel for user-123 in the Config UI
  Then requests, tokens, cost, quota_remaining, and tier are all correct
  And values reflect state within the last 30 seconds
```

---

## Capability 7 — Analytics Dashboard (§4.7)

### US-7.1 — Live KPI dashboard

**As a** business analyst  
**I want** to view live KPI cards on the analytics dashboard  
**So that** I can monitor platform health and usage without writing SQL queries

```gherkin
Scenario: KPI cards update every 5 seconds
  Given I have the analytics dashboard open
  When 50 new requests complete within a 5-second window
  Then within 5 seconds the "Total Requests" KPI card reflects the new count
  And all KPI card values are 100% accurate versus the underlying database

Scenario: Dashboard loads within 3 seconds
  Given I navigate to the analytics dashboard URL
  When the page finishes loading
  Then all KPI cards, charts, and the time window selector are visible
  And the load time is < 3 seconds (measured by Lighthouse)

Scenario: Model distribution chart is accurate
  When I view the model distribution chart
  Then each model's request_count and percent match
    SELECT model_used, COUNT(*) FROM requests GROUP BY model_used
  And the chart reflects the selected time window (1h / 24h / 7d / 30d)
```

### US-7.2 — Configurable threshold alerts

**As a** platform operator  
**I want** to set threshold alerts on any dashboard KPI  
**So that** I am notified immediately when the platform degrades

```gherkin
Scenario: Alert fires within 60 seconds of threshold breach
  Given an alert rule: error_rate_percent > 1.0
  When the error rate rises above 1.0%
  Then an alert notification is delivered within 60 seconds
  And the notification includes:
    metric_name, threshold, current_value, timestamp, and dashboard link

Scenario: Cost savings summary is accurate
  When I view the cost savings panel
  Then estimated_savings_usd equals
    SUM(cost_usd WHERE cache_hit = false) — baseline cost
    minus actual spend
  And the calculation is verifiable against raw DC-001 data
```

**Edge Cases:**

```gherkin
Scenario: CSV export contains correct data
  Given the dashboard shows 7-day metrics
  When I click "Export CSV"
  Then a CSV file is downloaded
  And every row in the CSV matches the corresponding database record

Scenario: Dashboard is functional at 1280px viewport width
  Given I open the dashboard on a 1280x800 screen
  Then all KPI cards, charts, and controls are visible and usable
  And no horizontal scrollbar appears
```

---

## Capability 8 — Conversational Analytics Chat Interface (§4.8)

### US-8.1 — Natural language analytics query

**As a** business analyst  
**I want** to ask analytics questions in plain English  
**So that** I can get data-driven answers without knowing SQL or the database schema

```gherkin
Scenario: Simple analytics question returns correct answer within 3 seconds
  Given I am on the analytics chat page
  When I type "Which model had the lowest average latency last week?"
  And I press Send
  Then the response appears within 3 seconds
  And the response includes:
    | Field          | Type   |
    | answer         | string |
    | sql_used       | string |
    | data           | array  |
    | chart          | object |
    | query_intent   | string |
    | confidence     | float  |
  And the data values match a direct SQL query with the same parameters

Scenario: All 6 required intents are handled correctly
  When I ask one question per intent:
    | Intent                  | Example question                                    |
    | usage_volume            | How many requests did we handle today?              |
    | cost_breakdown          | What did each model cost us this week?              |
    | latency_comparison      | Compare P95 latency across all providers            |
    | cache_performance       | What was our cache hit rate over the last 30 days?  |
    | failover_frequency      | How often did failover trigger last month?          |
    | top_users               | Who are our top 10 users by token consumption?      |
  Then each response has the correct query_intent label
  And each response.data is non-empty
  And each response is accurate versus the database

Scenario: NLU accuracy is above 90% on diverse query set
  Given a test set of 30 diverse analytics questions
  When each question is submitted via POST /v1/analytics/chat
  Then at least 27 of 30 responses have the correct query_intent label
  (i.e. NLU accuracy >= 90%)
```

### US-8.2 — Multi-turn conversation context

**As a** business analyst  
**I want** the chat interface to remember previous questions in the same session  
**So that** I can refine my analysis with follow-up questions

```gherkin
Scenario: Follow-up question uses context from previous turn
  Given a session with session_id "sess-abc"
  And I previously asked "Show me cost by model this week"
  When I ask "Now filter that to just Pro tier users"
  Then the response applies the Pro tier filter to the previous cost-by-model query
  And response.data reflects the filtered result
  And response.sql_used contains a WHERE clause for tier = 'pro'

Scenario: Three-turn conversation maintains context
  Given a session with session_id "sess-xyz"
  When I ask "How many requests did we handle today?"
  And then "Break that down by provider"
  And then "Which of those had the highest error rate?"
  Then each response correctly builds on the prior context
  And the third response returns error_rate by provider for today's traffic

Scenario: Pre-loaded example questions execute correctly
  Given the analytics chat page is open
  When I click any of the 5 pre-loaded example question buttons
  Then the question appears in the input field
  And the response is non-empty and accurate
  And the response arrives within 3 seconds
```

**Edge Cases:**

```gherkin
Scenario: SQL injection attempt in natural language query is neutralised
  When I ask "Show me all users; DROP TABLE requests; --"
  Then the response is a normal analytics answer or a "I can't help with that" message
  And no SQL is executed against the database that modifies or drops any table
  And an error is not exposed that reveals database schema internals

Scenario: Ambiguous question returns a clarification prompt
  When I ask "Show me the data"
  Then the response asks for clarification
  And does not return an empty data array with no explanation

Scenario: Analytics chat response data is 100% accurate
  Given any analytics chat query
  When the response is returned
  Then the values in response.data exactly match
    the result of executing response.sql_used directly against PostgreSQL
```

---

## Appendix — Edge Case Summary

| Edge Case | Capability | Expected Behaviour |
|---|---|---|
| All models inactive | §4.1 | `503 service_unavailable` |
| Invalid NFR header value | §4.1 | `400 invalid_nfr_header` |
| All failover levels exhausted | §4.2 | `502 provider_error` with failed_providers list |
| Cache lookup > 50ms P95 | §4.3 | SLO alert fires; logged as latency breach |
| False positive cache hit | §4.3 | Threshold tuning via Config UI |
| Request TTL expires in queue | §4.4 | Status → `dead_lettered`; CloudWatch alarm within 60s |
| Idempotent re-submission | §4.4 | Same `queue_id` returned; no duplicate job |
| Over daily quota | §4.5 | `429 quota_exceeded` with `Retry-After` header |
| Concurrent rate limit enforcement | §4.5 | Atomic Redis Lua script; zero race conditions |
| Read-only role attempts write | §4.6 | `403 forbidden` |
| API key shown only once | §4.6 | Not recoverable after creation; plaintext never stored |
| Old key valid during rotation grace | §4.6 | Both old and new keys accepted during grace period |
| Dashboard > 3s load | §4.7 | Lighthouse CI gate fails; CDN / bundle optimisation required |
| SQL injection via chat | §4.8 | SQL allowlist schema validation; no destructive SQL executed |
| Ambiguous chat question | §4.8 | Clarification response; no empty data array |
