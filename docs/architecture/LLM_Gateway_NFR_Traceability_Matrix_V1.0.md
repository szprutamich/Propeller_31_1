# LLM Gateway — NFR Traceability Matrix

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §4, §5, §6, §10, §11, §12  
**Implements Plan A artifact:** A3  

> Each row maps one RFP requirement to: the architecture control that satisfies it,  
> the measurable metric target, and the validation evidence artifact required for  
> Phase 5 acceptance. Rows marked **[P0]** must be verified before implementation  
> scale-out beyond Sprint 2.

---

## Table of Contents

1. [Functional Requirements Traceability — §4](#1-functional-requirements-traceability--4)
2. [Architecture Requirements Traceability — §5.1](#2-architecture-requirements-traceability--51)
3. [Technology Stack Traceability — §5.2](#3-technology-stack-traceability--52)
4. [API Contract Traceability — §5.3](#4-api-contract-traceability--53)
5. [Data Requirements Traceability — §5.4](#5-data-requirements-traceability--54)
6. [Security & Compliance Traceability — §5.5](#6-security--compliance-traceability--55)
7. [Performance SLA Traceability — §5.6](#7-performance-sla-traceability--56)
8. [Provider Integration Traceability — §5.7](#8-provider-integration-traceability--57)
9. [Governance & Day-2 Traceability — §10](#9-governance--day-2-traceability--10)
10. [Performance Validation Protocol Traceability — §11](#10-performance-validation-protocol-traceability--11)
11. [Data Governance Traceability — §12](#11-data-governance-traceability--12)
12. [Coverage Summary](#12-coverage-summary)

---

## 1. Functional Requirements Traceability — §4

### §4.1 NFR-Based Model Auto-Selection

| AC | Requirement | Architecture Control | Metric Target | Validation Evidence |
|---|---|---|---|---|
| AC-1.1 | Parse `X-NFR-Latency`, `X-NFR-Cost`, `X-NFR-Accuracy` headers; missing → default `medium`/`standard` | NFR Parser middleware (Sprint 1); header enum validation in Pydantic model | 100% parsing accuracy on valid inputs | Unit test suite: all valid header combinations (AC-1.4); integration test with missing headers |
| AC-1.2 | Model selection within 10ms using weighted matrix (latency 30%, cost 40%, accuracy 30%) | Model Selection Engine; model scores loaded from Redis `model:registry` (DC-002 <10ms read) | <10ms P95 selection latency | Gateway overhead benchmark (isolated); OTel span `model_selection` |
| AC-1.3 | Response includes `model_used`, `selected_reason`, `latency_ms`, `cost` in metadata | API Contract A1 §5 — metadata block mandatory on every `200 OK` | 100% of responses contain metadata block | Integration test asserting metadata fields present on every response |
| AC-1.4 | NFR header parsing: 100% accuracy across all valid combinations | Pydantic strict enum validation; 18 valid combinations (3×3×2) | 100% | Parameterised unit test covering all 18 NFR header combinations |
| AC-1.5 | Model selection accuracy >95% across 50-NFR-combination test suite | NFR mapping table (DC-004 `nfr_mapping`); weighted score deterministic | >95% correct model selected | Automated test suite: 50 NFR combinations vs expected model |

### §4.2 Intelligent Failover Routing

| AC | Requirement | Architecture Control | Metric Target | Validation Evidence |
|---|---|---|---|---|
| AC-2.1 | Failover within 500ms on primary failure; no error returned to client | Failover Engine; circuit breaker state in Redis (DC-007); provider timeout: 450ms to allow 50ms for failover overhead | <500ms failover execution | Simulation test: `POST /v1/admin/simulate-failure` + latency measurement |
| AC-2.2 | 4-level failover chain: provider → region → model family → cross-family | Failover chain config (DC-004 `failover_chain`); Failover Engine iterates levels in order | All 4 levels operational and tested | Integration test: simulate failure at each level; assert correct next-level routing |
| AC-2.3 | Circuit breaker: isolate failing provider; configurable thresholds and cooldown | Circuit breaker state in Redis (DC-007 `cb:{provider}:{region}`); failure_threshold, cooldown configurable via DC-004 | Opens after N failures; recovers after cooldown | Phase 3 gate: 5 consecutive failures → open; auto-recovers after 60s |
| AC-2.4 | Canary traffic reintroduction on recovery | Circuit breaker half-open state (DC-007); configurable `half_open_count` | Configurable canary %; validated | Integration test: circuit open → cooldown → 3 canary requests → full recovery |
| AC-2.5 | All failover events logged with `model_attempted`, `failure_reason`, `failover_level`, `final_model_used` | `failover_chain` JSONB in DC-001 per-request record; structured log event `event_type: failover` | 100% of failover events captured | Query `requests` table during failover simulation; assert all fields populated |
| AC-2.6 | Admin endpoint to simulate provider failure | `POST /v1/admin/simulate-failure` (API Contract A1 §13) | Simulation does not affect non-targeted traffic | Integration test: simulate + send requests to other providers; assert no impact |

### §4.3 Semantic Caching

| AC | Requirement | Architecture Control | Metric Target | Validation Evidence |
|---|---|---|---|---|
| AC-3.1 | Every request evaluated against cache before routing to provider | Semantic Cache Service; Redis exact-hash check → Qdrant cosine search pipeline (DC-006) | 100% of requests evaluated | OTel span `cache_lookup` present on 100% of completion requests |
| AC-3.2 | Cache hit within 50ms P95; similarity threshold configurable | Redis L1 check + Qdrant search; threshold from active routing config (DC-004) | P95 cache lookup <50ms | Load test: measure `cache_lookup` span P95 under §11 validation profile |
| AC-3.3 | Response metadata: `cache_hit`, `similarity_score`, `cache_age_seconds` | API Contract A1 §5 metadata block | 100% present when cache_hit=true | Integration test: repeated prompt → assert all 3 fields populated on hit |
| AC-3.4 | Similarity threshold configurable at runtime via Config UI without restart | Threshold stored in DC-004 `routing_config`; propagated to cache service via Redis within 30s | Change propagates <30s | Config UI test: change threshold → time until next request uses new value |
| AC-3.5 | Hit rate >30% within 7 days, >40% within 30 days | Semantic Cache + production traffic pattern | >30% @ day 7; >40% @ day 30 | Analytics dashboard `cache_hit_rate_percent`; queried from DC-001 |
| AC-3.6 | False positive rate <0.1% | Threshold default 0.95; semantic evaluation on diverse test corpus | <0.1% false positives | Automated test corpus: 1,000 semantically dissimilar prompt pairs; assert no false hit |
| AC-3.7 | Cache stats endpoint: `total_entries`, `hit_rate`, `miss_rate`, `estimated_cost_savings` | `GET /v1/cache/stats` (API Contract A1 §8) | Accurate within 60s | Integration test: known cache state → call stats → assert values match |

### §4.4 Request Queuing & 429 Prevention

| AC | Requirement | Architecture Control | Metric Target | Validation Evidence |
|---|---|---|---|---|
| AC-4.1 | Requests exceeding rate limit → `202 Queued` with wait time estimate | RabbitMQ priority queue (ADR-006); rate limiter triggers enqueue instead of reject | 100% of throttled requests queued (never rejected) | Load test at 2× tier limit; assert zero 429s; assert all receive 202 |
| AC-4.2 | Priority ordering: Enterprise > Pro > Basic > Free | RabbitMQ `x-max-priority` queue; KEDA consumer priority awareness | Enterprise requests processed before lower tiers under concurrent load | Concurrent load test: mix of all 4 tiers; measure processing order from DC-001 |
| AC-4.3 | Auto-scale consumers within 60s of queue depth threshold breach | KEDA `RabbitMQTrigger` ScaledObject; threshold configurable (default 100 messages) | Consumer scale-up within 60s | Load test: ramp to queue depth > threshold; measure time-to-new-consumer from KEDA metrics |
| AC-4.4 | Queue P95 wait time <200ms under normal operating conditions | RabbitMQ consumer pool; KEDA auto-scale | P95 queue wait <200ms | OTel span `queue_wait` P95 under §11 steady-state load profile |
| AC-4.5 | Zero provider-side HTTP 429 errors over 72-hour sustained load | Rate limiter + queue prevents provider-side overrun; per-provider token budget enforced | 0 provider 429s | 72-hour load test; query provider error logs; assert 0 occurrences of `429` |
| AC-4.6 | Dead-letter path for requests exceeding max wait time; alertable and replayable | RabbitMQ DLX/DLQ per tier (ADR-006); `dead_lettered` status in DC-007 | Dead-letter captured; alert fires within 60s | Integration test: set TTL=5s; send slow request; assert DLQ entry + CloudWatch alarm |

### §4.5 Tier-Based Throttling

| AC | Requirement | Architecture Control | Metric Target | Validation Evidence |
|---|---|---|---|---|
| AC-5.1 | Per-API-key deterministic quota enforcement per tier | Token bucket in Redis (`ratelimit:{user_id}:minute`); tier limits from DC-003 | 100% accurate tier enforcement | Automated test: send exactly at-limit and over-limit for all 4 tiers; assert correct response |
| AC-5.2 | Over-minute-limit → queued; over-daily-limit → 429 with `Retry-After` | Rate limiter logic; daily counter in Redis; `Retry-After` header computed from reset time | Queue on minute overflow; 429 on daily quota | Integration test: exhaust daily quota; assert `429 quota_exceeded` + `Retry-After` header |
| AC-5.3 | `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset` on every response | Gateway response middleware injects headers from Redis rate limit state | 100% of responses include all 3 headers | Integration test: any authenticated response; assert all 3 headers present and correct |
| AC-5.4 | Tier change via Config UI effective within 30s without restart | Tier propagation: PostgreSQL write → Redis `tier:{user_id}` update within 30s (DC-003) | <30s propagation | Config UI test: change tier; measure time until new limits enforced via API response headers |
| AC-5.5 | Burst allowances: Free+5, Basic+50, Pro+200, Enterprise custom | Token bucket burst parameter per tier (DC-003 `quota_daily_limit`); burst configurable | Burst allows configured excess | Automated test: send at-limit + burst amount; assert all succeed; send 1 more; assert queued |
| AC-5.6 | Rate limit accuracy 100% across all tiers and burst scenarios | Redis atomic INCR + token bucket; no race conditions (Lua script for atomic check-and-decrement) | 100% accuracy | Concurrent load test: all 4 tiers simultaneously; assert 0 incorrect decisions |
| AC-5.7 | Quota notification at 80% and 100% daily consumption | Quota notification worker; Redis `quota:notified:{user_id}:80/100` dedup flags; email/webhook delivery | Notification delivered within 60s of threshold | Integration test: exhaust to 80% quota; assert notification sent within 60s |

### §4.6 Routing Configuration UI

| AC | Requirement | Architecture Control | Metric Target | Validation Evidence |
|---|---|---|---|---|
| AC-6.1 | Model catalog: capability scores, cost, status, enable/disable toggle | `GET /v1/models` + `PUT /v1/models/{id}`; React model catalog page | Toggle persisted and propagated within 30s | UI test: disable model; assert not selected by routing engine within 30s |
| AC-6.2 | Drag-and-drop failover chain reorder; effective within 30s | `PUT /v1/routing`; React DnD reorder; propagation via Redis `routing:active` | <30s propagation | UI test: reorder failover chain; simulate failure; assert new order used within 30s |
| AC-6.3 | Similarity threshold slider (0.70–0.99); no restart required | `PUT /v1/routing` with `similarity_threshold`; propagated to cache service | <30s propagation | UI test: change threshold; send borderline similarity prompt; assert new threshold applied |
| AC-6.4 | User management: view keys, assign tiers, generate keys | `GET/POST /v1/users`, `PUT /v1/users/{id}/tier`; React user management page | Immediate reflection in rate limiting | UI test: create user; assign Pro tier; assert Pro limits enforced on first request |
| AC-6.5 | All config changes logged in audit trail with operator identity, timestamp, before/after values | DC-005 audit log; audit trail page in Config UI (`GET /v1/audit` — Phase C) | 100% of changes audited | Integration test: make config change; query audit log; assert all fields populated |
| AC-6.6 | UI loads <2s; functional from 1280px+ | React optimised build; CDN-served static assets | <2s load time | Lighthouse test in CI; viewport test at 1280px |
| AC-6.7 | Per-API-key usage panel: requests, tokens, cost, quota, tier — accurate within 30s | Analytics metrics endpoint aggregated from DC-001 by `user_id`; UI polls every 30s | <30s data lag | Integration test: send N requests; after 30s assert usage panel reflects correct count |

### §4.7 Analytics Dashboard

| AC | Requirement | Architecture Control | Metric Target | Validation Evidence |
|---|---|---|---|---|
| AC-7.1 | Live KPI cards updating every 5s: requests, cache hit rate, avg latency, cost, active models, error rate | `GET /v1/analytics/metrics` polled every 5s; React dashboard | 100% accuracy vs DB | Automated test: known request set → query metrics → assert values match raw DC-001 counts |
| AC-7.2 | Model distribution chart with time window selector | `GET /v1/analytics/metrics?window=` with `model_distribution` breakdown | 100% accuracy | Chart data cross-validated against `SELECT model_used, COUNT(*) FROM requests` |
| AC-7.3 | Request volume time series with P50/P95/P99 latency overlay | Time series aggregation from DC-001; 1-minute buckets | Accurate per-minute counts | Automated test: known request volume → assert time series counts |
| AC-7.4 | Cost analytics by model, provider, tier | DC-001 `cost_usd` aggregated by dimension; `GET /v1/analytics/metrics` dimensional filters | 100% accuracy | Cost breakdown cross-validated against `SUM(cost_usd) GROUP BY model_used, provider_used, tier_at_request` |
| AC-7.5 | Dashboard loads <3s; 100% data accuracy | CDN static assets; optimised React bundle | <3s load; 100% accuracy | Lighthouse + automated accuracy test |
| AC-7.6 | CSV and PDF export of displayed metrics | Export endpoint (Phase C); client-side PDF generation | Both formats downloadable | UI test: click export; assert file download; validate data matches screen |
| AC-7.7 | Configurable threshold alerts on any KPI | Alert rule storage in PostgreSQL `alert_rules` table; CloudWatch alarm integration | Alert triggers within 60s | Integration test: set error rate alert 1%; trigger 1% error rate; assert alert within 60s |
| AC-7.8 | Alert delivery within 60s; includes metric name, threshold, value, timestamp, link | Alert worker; email/in-app delivery; CloudWatch alarm action | <60s delivery | Measured from threshold breach timestamp to notification receipt |
| AC-7.9 | Cost savings summary: caching savings, routing savings, combined % reduction | Savings calculation from DC-001 `cache_hit` + `cost_usd`; baseline = most expensive provider | Accurate savings figures | Cross-validated: `SUM(cost_usd WHERE cache_hit=false)` vs `COUNT(cache_hit=true) × avg_cost` |

### §4.8 Conversational Analytics Chat Interface

| AC | Requirement | Architecture Control | Metric Target | Validation Evidence |
|---|---|---|---|---|
| AC-8.1 | Free-text question → NL answer + query used + chart within 3s | `POST /v1/analytics/chat`; NLU → SQL → LLM pipeline | <3s P95 response | Load test: 50 concurrent chat requests; measure P95 latency |
| AC-8.2 | Correct interpretation of: usage volume, cost breakdown, latency comparison, cache performance, failover frequency, top users | Intent classifier + entity extractor; SQL template library per intent | All 6 intents handled correctly | Automated test: 5 queries per intent; assert correct `query_intent` + non-empty `data` |
| AC-8.3 | Chat response data 100% accurate vs direct DB query | SQL validated against allowlist schema; result cross-checked by test harness | 100% accuracy | Automated test: chat query → compare result with direct PostgreSQL query for same parameters |
| AC-8.4 | Multi-turn context across ≥3 follow-up questions | `session_id` + `conversation_history` in DC-006; context injected into LLM prompt | ≥3 turns with correct context | Integration test: 3-step conversation (filter → refine → compare); assert context maintained |
| AC-8.5 | ≥5 pre-loaded example questions; single-click executable | React chat UI; example buttons; `POST /v1/analytics/chat` with pre-filled question | All 5 execute successfully | UI test: click each example button; assert non-empty response |
| AC-8.6 | NLU accuracy >90% across 30-query test set | Intent classifier validation suite | >90% correct intent | Automated test: 30 diverse queries; assert `query_intent` matches expected label |

---

## 2. Architecture Requirements Traceability — §5.1

| Requirement | Architecture Control | Metric Target | Validation Evidence |
|---|---|---|---|
| Layered architecture; independently deployable layers | ADR-001; separate K8s Deployments per service | Each service deployable independently | Deployment test: deploy/restart single service; assert no cascading failure |
| Stateless request handling | Gateway pods carry no in-memory session state; all state in Redis/PostgreSQL | Gateway restarts in <30s without data loss | Kill gateway pod; assert in-flight requests complete via queue; no lost state |
| Provider abstraction boundary | Provider Adapter Layer; `complete / embed / health / cost` interface | New provider added without routing layer change | Integration test: add mock provider; assert routing layer unchanged |
| Loose coupling: no direct cross-layer data store access | Enforced by network policy; services expose APIs only | No direct DB connections from non-owner service | K8s NetworkPolicy audit; assert only DB-owner pod connects to RDS |
| Horizontal scalability | HPA on gateway + consumer pods; Redis/RDS handle shared state | Scale to >10K RPS via replica increase | Load test: horizontal scale-out; assert linear throughput increase |
| Container-first deployment | All services containerised; Helm charts; local `start.sh` | Local stack starts from `start.sh` | Phase 1 gate: local startup test; all health checks green |
| Config without redeployment | All routing/config changes via `PUT /v1/routing`; propagated via Redis | <30s propagation; no pod restart | Config change test: measure propagation time |

---

## 3. Technology Stack Traceability — §5.2

| Mandatory constraint | Implementation | Evidence |
|---|---|---|
| PostgreSQL | AWS RDS PostgreSQL 15 | RDS instance in Terraform; connection string in AWS SM |
| Redis | AWS ElastiCache Redis 7 | ElastiCache cluster in Terraform |
| Kubernetes | AWS EKS (single region, multi-AZ per Q7) | EKS cluster Terraform module |
| Prometheus-compatible metrics | All services expose `/metrics`; Prometheus scrape config | `curl /metrics` returns valid Prometheus exposition format |
| Grafana dashboard | Grafana deployed in K8s; dashboards as code (JSON) | Dashboard JSON committed to repo |
| OpenTelemetry | OTel SDK in all services; OTel Collector sidecar | Traces visible in Jaeger/X-Ray |
| Centralised structured logging | CloudWatch Logs; structured JSON log schema (Security Annex §8) | Log entries parseable by CloudWatch Insights |
| AWS Secrets Manager | All credentials via AWS SM + External Secrets Operator | No secrets in Helm values or source code (CI gate) |
| Vector similarity store | Qdrant (cosine similarity, 1536-dim) | Qdrant collection `semantic_cache` operational; cosine search functional |
| Queue | RabbitMQ (ADR-006) | RabbitMQ cluster via K8s Operator; AMQPS connections confirmed |

---

## 4. API Contract Traceability — §5.3

| Requirement | Implementation | Evidence artifact |
|---|---|---|
| Versioned API (`/v1/...`) | All endpoints under `/v1` prefix | API Contract A1; OAS 3.1 spec (Phase 5) |
| API key on all gateway endpoints | Auth middleware on every route | Security Annex §2; integration test |
| NFR hint headers on every request | NFR Parser middleware; enum validation | API Contract A1 §3; AC-1.1 test |
| Response metadata block | Mandatory `metadata` object in `200 OK` schema | API Contract A1 §5; AC-1.3 test |
| `202 Queued` with `queue_id`, `status_url`, `retry_after_seconds` | Queued response schema (API Contract A1 §5) | AC-4.1 integration test |
| Queue lifecycle states: `queued → processing → completed → failed → expired → dead_lettered` | DC-007 queue state; `GET /v1/queue/{id}/status` | API Contract A1 §6; ADR-006 |
| Idempotency mechanism | `Idempotency-Key` header; Redis 5-min TTL (DC-007) | API Contract A1 §6; idempotency integration test |
| Status retention after terminal state | 24h for completed/failed; 7d for dead_lettered (DC-007) | API Contract A1 §6 |
| Management + observability endpoints | 18 endpoints across 7 functional areas | API Contract A1 §15 endpoint table |
| OpenAPI specification | Full OAS 3.1 YAML — Phase 5 deliverable | Phase 5 gate checklist |

---

## 5. Data Requirements Traceability — §5.4

| Requirement | Data Contract | Evidence |
|---|---|---|
| Per-request record: all mandatory fields | DC-001 `requests` table schema | Migration script; integration test asserting all fields written |
| Model registry: all mandatory attributes | DC-002 `models` table schema | Migration script |
| Model registry read latency <10ms | DC-002 Redis read-through cache (`model:registry`, 30s TTL) | OTel span `model_registry_lookup` P95 benchmark |
| User record: tier, hashed key, quotas, reset schedule | DC-003 `users` table schema | Migration script; SHA-256 hash confirmed in test |
| Tier propagation <30s | DC-003 Redis `tier:{user_id}` key; propagation worker | Config change propagation test |
| Routing config durable + runtime-configurable | DC-004 `routing_config` table + Redis snapshot | Config change test |
| Audit trail: operator identity, timestamp, before/after | DC-005 `audit_log` schema; append-only | Audit log integration test |
| Semantic cache: embedding, response, TTL, hit counter | DC-006 Qdrant collection schema | Cache integration test |
| Operational state: rate limit, queue, circuit breaker, provider health | DC-007 Redis key patterns | Integration tests per state type |

---

## 6. Security & Compliance Traceability — §5.5

| Requirement | Control | Section | Validation Evidence |
|---|---|---|---|
| API key auth on all gateway endpoints | Auth middleware; SHA-256 hash lookup | Security Annex §2 | Integration test: invalid key → 401 |
| JWT auth for Config UI | RS256 JWT; role claim | Security Annex §2 | Integration test: expired JWT → 401 |
| RBAC: user / admin / read-only | Endpoint permission matrix | Security Annex §1 | Permission matrix integration test for all 18 endpoints |
| TLS 1.3 external | ACM cert; TLS 1.3-only load balancer policy | Security Annex §3 | `nmap --script ssl-enum-ciphers`; assert TLS 1.3 only |
| mTLS internal | Service mesh strict mode | Security Annex §3 | Istio/App Mesh audit; NetworkPolicy check |
| AES-256 at rest | AWS KMS CMK per store | Security Annex §4 | AWS Config rule: `rds-storage-encrypted`, `elasticache-replication-group-encrypted` |
| API keys as one-way hash | SHA-256; plaintext never stored | Security Annex §4, §5 | DB inspection: assert no plaintext key in any column |
| Key rotation without restart | Grace period rotation; Redis active_keys | Security Annex §5 | Rotation test: rotate key; assert old key works during grace period; assert new key works immediately |
| Key revocation without restart | SADD revoked_keys; O(1) check | Security Annex §5 | Revocation test: revoke; next request → 401; no restart |
| AWS Secrets Manager; no secrets in code | External Secrets Operator; CI secret detection | Security Annex §6 | CI Trufflehog scan; `detect-secrets` pre-commit |
| Input validation + injection protection | Pydantic strict; ORM; ESLint no-eval | Security Annex §7 | SAST scan report |
| Audit logging: all API calls + admin actions | DC-005 + structured log `event_type` | Security Annex §8 | Audit log completeness test |
| Zero critical/high CVEs at delivery | CI/CD SAST + image scan + dep scan | Security Annex §9, §10 | Phase 5 scan reports |

---

## 7. Performance SLA Traceability — §5.6

| SLA Metric | Target | Architecture Control | Measurement Method | Evidence Artifact |
|---|---|---|---|---|
| Cached response latency (P95) | <500ms | Redis L1 hit <5ms + Qdrant P95 <50ms + gateway overhead <100ms = well within 500ms | OTel span `total_request` P95 on cache-hit requests | Load test report §11 profile |
| Uncached response latency (P95) | <2,000ms | Gateway overhead <100ms + LLM call budget ~1,800ms | OTel span `total_request` P95 on cache-miss requests | Load test report |
| Gateway processing overhead (excl. LLM) | <100ms | Auth (<5ms) + NFR parse (<1ms) + model select (<10ms) + cache lookup (<50ms) + logging (<5ms) = <71ms headroom | OTel span `gateway_overhead_ms` (stored in DC-001) | Overhead benchmark (isolated, no LLM call) |
| Throughput | >10,000 RPS | Stateless gateway pods; HPA; Redis atomic operations | Locust/k6 load test measuring sustained RPS | Load test report with RPS plateau chart |
| Cache lookup latency (P95) | <50ms | Redis exact-match O(1) + Qdrant cosine search | OTel span `cache_lookup` P95 | Cache latency benchmark |
| Failover execution time | <500ms | Provider timeout 450ms; failover engine adds <50ms overhead | OTel span `failover_total` | Failover simulation test with timing |
| Queue processing latency (P95) | <200ms | RabbitMQ consumer; KEDA auto-scale keeps queue shallow | OTel span `queue_wait` P95 | Queue latency under §11 load profile |
| System availability | >99.95% | Multi-AZ EKS; RDS Multi-AZ; ElastiCache Multi-AZ; RabbitMQ 3-node cluster | Uptime measured over 72h load test + 30-day production window | Uptime report; CloudWatch availability metric |
| Error rate | <0.1% | Circuit breaker; failover chain; DLQ for unrecoverable requests | `error_rate_percent` from DC-001 (`status = 'error'` / total) | Load test error rate measurement |
| Auto-scale response time | <2 minutes trigger → capacity | KEDA HPA on gateway pods; KEDA RabbitMQTrigger on consumers | Time from metric breach to new pod Ready | K8s event log + pod Ready timestamp |
| Config propagation | <30 seconds | PostgreSQL write → Redis publish → consumer poll (max 30s) | Timestamp diff: `PUT /v1/routing` response → next request using new config | Config propagation integration test |

---

## 8. Provider Integration Traceability — §5.7

| Requirement | Architecture Control | Validation Evidence |
|---|---|---|
| Minimum 3 providers with live integration | Provider Adapter: OpenAI, Anthropic, Google (Phase 1); Azure OpenAI (Phase 3) | Phase 1 gate: all 3 providers return valid normalised responses |
| Multi-provider failover demonstrated | Failover Engine Level 1 (same model, different provider) | Failover simulation test: OpenAI failure → Azure OpenAI response |
| Multi-AZ failover for at least one provider | AWS (single region, multi-AZ per Q7); provider health check per endpoint | Health check detects AZ-level degradation; routes to healthy AZ endpoint |
| Model profiles: low latency, low cost, high quality | NFR mapping table (DC-004): at least one model per profile | NFR accuracy test: AC-1.5 test suite validates profile-to-model mapping |
| New provider without routing-layer changes | Provider Adapter interface (ADR-001); only adapter layer modified | Mock provider integration test: new adapter added; routing layer test suite passes unchanged |
| Provider abstraction: `complete / embed / health / cost` | Provider Adapter interface definition | Contract test: each provider adapter implements all 4 methods |
| Abstraction normalises auth, request format, response, errors | Adapter layer unit tests per provider | Unit test: each adapter maps provider error codes to gateway error model |

---

## 9. Governance & Day-2 Traceability — §10

> Governance artifacts are Phase C deliverables. This table records current traceability status.

| Requirement (§10) | Status | Planned Artifact |
|---|---|---|
| Weekly steering meeting cadence (§10.1) | 🟡 Not yet specified | Governance & Day-2 Ops Package (Phase C: C3) |
| Weekly architecture checkpoint (§10.1) | 🟡 Not yet specified | C3 |
| RACI table (§10.2) | 🟡 Not yet specified | C3 |
| Formal change-control process (§10.3) | 🟡 Not yet specified | C3 |
| Day-2 ops: on-call rota, Sev1/2/3 runbooks (§10.4) | 🟡 Not yet specified | C3 |
| Patch cadence and backup/restore test schedule (§10.4) | 🟡 Not yet specified | C3 |
| Incident response targets (§10.4) | 🟡 Not yet specified | C3 |

---

## 10. Performance Validation Protocol Traceability — §11

> Validation protocol artifacts are Phase C deliverables (C1). This table records current traceability status.

| Requirement (§11) | Status | Planned Artifact |
|---|---|---|
| Warm/cold cache load mix (§11.1) | 🟡 Not yet specified | Performance Validation Plan (Phase C: C1) |
| Tier traffic mix (§11.2) | 🟡 Not yet specified | C1 |
| Failover impairment scenarios (§11.3) | 🟡 Not yet specified | C1 |
| 30-minute steady-state sustained run (§11.3) | 🟡 Not yet specified | C1 |
| P95/P99 measurement rules (§11.4) | 🟡 Not yet specified | C1 |
| Evidence package schema (§11.4) | 🟡 Not yet specified | C1 |
| Reproducible load test scripts | 🟡 Not yet specified | C1 |

---

## 11. Data Governance Traceability — §12

| Requirement (§12) | Architecture Control | Status | Planned Artifact |
|---|---|---|---|
| Retention windows per data class (§12.1) | DC-002 through DC-007 retention policy matrix | ✅ Specified in Data Contracts A2 §9 | — |
| Retention-driven deletion job (§12.1) | `retention-cleanup` CronJob; DC-005 audit record before delete | ✅ Specified in Data Contracts A2 §9 | — |
| Privacy controls: prompt content not in logs (§12.2) | Security Annex §8 prohibited fields list | ✅ Specified | — |
| Controlled access to cached prompt content (§12.2) | RBAC: `response_payload` in Qdrant access-controlled per role | 🟡 Role-based Qdrant access not yet fully specified | Phase C: C4 |
| Deletion / right-to-remove workflow (§12.3) | DC-003 anonymisation; DC-005 deletion audit record | ✅ Workflow defined in Data Contracts A2 §9 | — |
| Sensitive data access auditability (§12.4) | DC-005 `audit_log`; `event_type: data_deleted / data_exported` | ✅ Audit record schema defined | — |
| Anomaly detection on data access (§12.4) | 🔴 Not yet specified | CloudWatch anomaly detection on DC-005 read volume | Phase C: C4 |
| Legal hold process (§12.1) | DC-002 through DC-007 retention matrix notes suspension | 🟡 Process not yet operationalised | Phase C: C4 |

---

## 12. Coverage Summary

| RFP Section | Requirements | ✅ Fully traced | 🟡 Partially traced | 🔴 Not yet traced |
|---|:---:|:---:|:---:|:---:|
| §4 Functional (AC-1.1 to AC-8.6) | 42 | 42 | 0 | 0 |
| §5.1 Architecture | 7 | 7 | 0 | 0 |
| §5.2 Technology Stack | 10 | 10 | 0 | 0 |
| §5.3 API Contract | 10 | 10 | 0 | 0 |
| §5.4 Data Requirements | 9 | 9 | 0 | 0 |
| §5.5 Security & Compliance | 13 | 13 | 0 | 0 |
| §5.6 Performance SLAs | 11 | 11 | 0 | 0 |
| §5.7 Provider Integration | 7 | 7 | 0 | 0 |
| §10 Governance & Day-2 | 7 | 0 | 0 | 7 |
| §11 Performance Validation | 7 | 0 | 0 | 7 |
| §12 Data Governance | 8 | 5 | 2 | 1 |
| **Total** | **131** | **114** | **2** | **15** |

**Plan A coverage: 114 / 131 requirements fully traced (87%).**  
Remaining 17 requirements are §10, §11, and §12 items deferred to Phase C artifacts (C1, C3, C4) as planned.
