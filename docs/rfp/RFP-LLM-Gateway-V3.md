# REQUEST FOR PROPOSAL
## LLM Gateway Platform

---

| Field | Details |
|---|---|
| **Document Title** | Request for Proposal — LLM Gateway Platform |
| **RFP Reference** | RFP-LLM-GW-2026-001 |
| **Issuing Organization** | Internal Platform Engineering Division |
| **Issue Date** | August 27, 2026 |
| **Proposal Due Date** | September 17, 2026 |
| **Document Version** | 3.0 |
| **Classification** | Confidential — Vendor NDA Required |
| **Primary Contact** | Platform Engineering Procurement Desk |

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Background & Context](#2-background--context)
3. [Scope of Work](#3-scope-of-work)
4. [Functional Requirements](#4-functional-requirements)
5. [Technical Requirements](#5-technical-requirements)
6. [Evaluation Criteria](#6-evaluation-criteria)
7. [Proposal Submission Requirements](#7-proposal-submission-requirements)
8. [Project Timeline & Milestones](#8-project-timeline--milestones)
9. [Terms & Conditions](#9-terms--conditions)
10. [Delivery Governance & Day-2 Operations](#10-delivery-governance--day-2-operations)
11. [Performance Validation Protocol](#11-performance-validation-protocol)
12. [Data Governance, Retention & Privacy](#12-data-governance-retention--privacy)
13. [Commercial Normalization & Estimation Rules](#13-commercial-normalization--estimation-rules)
14. [Appendix A — Requirement Traceability Matrix](#appendix-a--requirement-traceability-matrix)
15. [Appendix B — Baseline Recommendations (Non-binding)](#appendix-b--baseline-recommendations-non-binding)

---

## 1. Executive Summary

### 1.1 Purpose of this RFP

The Internal Platform Engineering Division is issuing this Request for Proposal (RFP) to identify and engage a qualified vendor team capable of designing, implementing, and delivering a production-grade **LLM Gateway Platform**. The selected team will be responsible for the end-to-end delivery of the platform across a 20-week engagement, following the phased delivery plan set out in this document.

This RFP is addressed to **qualified vendor teams** who wish to propose their approach, team composition, technology choices, and delivery plan for the LLM Gateway Platform. All proposals will be evaluated against the formal scoring criteria defined in Section 6.

### 1.2 Platform Vision

The LLM Gateway Platform is an intelligent routing and management layer that sits between client applications and Large Language Model (LLM) providers. Its purpose is to abstract the complexity of multi-provider LLM usage, optimise cost through semantic caching and intelligent routing, ensure high availability through multi-level failover, and provide comprehensive observability through real-time analytics and a conversational data interface.

The platform will serve as the organisation's central control plane for all LLM interactions — enabling teams to consume AI capabilities reliably, cost-effectively, and at scale, without being coupled to any single provider or model.

### 1.3 Key Objectives

| # | Objective | Target Metric |
|---|---|---|
| 1 | **Cost Optimisation** | Reduce LLM API costs by 40–60% through semantic caching and intelligent routing |
| 2 | **High Availability** | Achieve >99.95% uptime through multi-provider, multi-region failover |
| 3 | **Performance** | Maintain P95 response time <500ms for cached requests, <2s for uncached |
| 4 | **Scalability** | Support 10,000+ requests per second with auto-scaling |
| 5 | **Observability** | Provide real-time analytics, cost tracking, and a conversational analytics interface |

---

## 2. Background & Context

### 2.1 Business Problem

As the organisation's adoption of Large Language Models accelerates, engineering teams are independently integrating with individual LLM providers — leading to a fragmented, costly, and operationally brittle AI infrastructure. The following pain points have been identified:

- **No Unified Abstraction Layer:** Each team manages its own provider credentials, retry logic, and error handling — resulting in duplicated engineering effort and inconsistent behaviour across services.
- **No Cost Control:** LLM API costs are growing without visibility or governance. There is no mechanism to route cheaper models for appropriate use cases or to cache repeated queries.
- **No Resilience:** When a single provider experiences degraded performance or an outage, dependent services fail without automatic recovery.
- **No Observability:** There is no centralised view of LLM usage, cost, latency, or model performance across teams.
- **No Access Control:** All teams have equivalent access to all models regardless of use case priority or business tier, making it impossible to enforce fair usage or cost allocation.

### 2.2 Strategic Alignment

The LLM Gateway Platform directly supports the following organisational strategic priorities:

- **AI Cost Leadership:** Establish the organisation as a lean operator of AI infrastructure through semantic caching and intelligent model selection.
- **Platform Reliability:** Ensure AI-powered products meet enterprise uptime standards through multi-level failover and circuit breaking.
- **Developer Velocity:** Give product teams a single, well-documented API endpoint for all LLM needs — eliminating per-team integration overhead.
- **Data-Driven Governance:** Enable leadership to make AI investment decisions based on real usage data, surfaced through the analytics dashboard and conversational interface.

### 2.3 Current State

Currently, LLM integrations exist in an ad hoc state:

- Direct API calls to individual providers (primarily OpenAI) from multiple services
- No semantic caching layer — identical or similar prompts are re-executed at full cost
- No failover — provider outages cause service degradation
- No rate limiting — risk of provider-imposed 429 errors disrupting production workloads
- No centralised analytics — cost and usage data is available only via individual provider dashboards
- No configuration UI — routing decisions are hardcoded in application logic

---

## 3. Scope of Work

### 3.1 In-Scope Capabilities

The selected team is required to deliver all eight (8) of the following capabilities as part of this engagement:

| # | Capability | Description |
|---|---|---|
| 1 | **NFR-Based Model Auto-Selection** | Parse custom request headers to automatically select the most appropriate LLM model from the configured backend pool based on non-functional requirements (latency, cost, accuracy) |
| 2 | **Intelligent Failover Routing** | On model call failure, execute intelligent multi-level routing: same model via different provider → same model in different region → different model from same family → cross-family fallback |
| 3 | **Semantic Caching** | Reduce LLM API costs by caching responses using vector similarity search, returning cached results for semantically equivalent queries above a configurable similarity threshold |
| 4 | **Request Queuing & 429 Prevention** | Queue incoming requests using a priority queue to prevent provider-side rate limit errors (HTTP 429), with tier-aware admission control and auto-scaling consumers |
| 5 | **Tier-Based Throttling** | Enforce per-user, per-tier rate limits (Free / Basic / Pro / Enterprise) with deterministic quota controls, burst allowances, and graceful degradation |
| 6 | **Routing Configuration UI** | Provide a web-based frontend for configuring routing rules, model priorities, failover chains, similarity thresholds, and user tier assignments — without requiring code changes |
| 7 | **Analytics Dashboard** | Deliver a real-time analytics dashboard showing request volume, latency distributions, cost trends, model usage, cache hit rates, provider health, and error rates |
| 8 | **Conversational Analytics Chat Interface** | Enable users to query live analytics data using natural language, with the system translating queries to executable queries, retrieving data, and returning structured responses with auto-generated charts |

### 3.2 Out-of-Scope Items

The following items are explicitly **not** required as part of this engagement:

- Fine-tuning or training of LLM models
- Hosting or self-serving of open-source models (e.g., on-premise GPU infrastructure)
- End-user-facing product features beyond the gateway, configuration UI, and analytics
- Mobile native applications
- Integration with payment or billing systems
- Legal or compliance certification (SOC 2, ISO 27001) — architecture must be designed to support these, but certification is out of scope
- Multi-tenancy with full organisational isolation (single-tenant deployment acceptable for v1)

### 3.3 Phased Delivery Overview

The platform must be delivered in five (5) sequential phases over 20 weeks. Each phase has defined entry criteria, deliverables, and milestone gates that must be satisfied before the next phase commences:

| Phase | Weeks | Focus Area |
|---|---|---|
| Phase 1 | 1–4 | Core Gateway & Basic Routing |
| Phase 2 | 5–8 | Semantic Caching & Queue Management |
| Phase 3 | 9–12 | Advanced Routing & Failover |
| Phase 4 | 13–16 | Configuration UI & User Management |
| Phase 5 | 17–20 | Analytics & Conversational Interface |

Full milestone details are provided in Section 8.

---

## 4. Functional Requirements

> **Agent Skill Applied:** Product Manager
> Each capability is expressed as a User Story with binary Acceptance Criteria.
> **Requirement classification:** Where an acceptance criterion includes a named algorithm, exact default value, or explicit provider/model example, that detail is a **baseline recommendation** unless explicitly marked mandatory elsewhere. Mandatory outcomes and SLA targets remain binding.

---

### 4.1 NFR-Based Model Auto-Selection

**As a** client application developer,
**I want** to declare my non-functional requirements (latency tolerance, cost sensitivity, accuracy need) via HTTP request headers,
**So that** the gateway automatically selects and routes to the most appropriate LLM model without requiring me to hardcode model names in my application.

**Acceptance Criteria:**
- [ ] AC-1.1: The gateway parses `X-NFR-Latency`, `X-NFR-Cost`, and `X-NFR-Accuracy` headers on every inbound request. Missing headers default to `medium` without returning an error.
- [ ] AC-1.2: The model selection mechanism evaluates active models against latency, cost, and accuracy preferences and selects a candidate within 10ms. A weighted matrix (latency 30%, cost 40%, accuracy 30%) is a baseline recommendation (Appendix B), not a mandatory implementation pattern.
- [ ] AC-1.3: The API response includes a `metadata` block containing `model_used`, `selected_reason`, `latency_ms`, and `cost` on every request.
- [ ] AC-1.4: NFR header parsing succeeds for 100% of valid inputs across all documented header value combinations.
- [ ] AC-1.5: Model selection accuracy (correct model chosen per declared NFR) is validated at >95% across a standardised test suite of 50 NFR combinations.

**Technical Context:**
- NFR header values: `low | medium | high` for Latency and Cost; `standard | high | critical` for Accuracy
- Model capability matrix must be configurable without code changes
- Additional optional headers: `X-Model-Preference`, `X-Context-Window`, `X-Stream-Required`

---

### 4.2 Intelligent Failover Routing

**As a** platform reliability engineer,
**I want** the gateway to automatically recover from LLM provider failures by routing to the next best available option,
**So that** client applications experience no visible interruption when a provider or model becomes unavailable.

**Acceptance Criteria:**
- [ ] AC-2.1: On primary model failure (timeout or 5xx error), the gateway attempts failover within 500ms to the next provider in the configured failover chain without returning an error to the client.
- [ ] AC-2.2: The failover chain implements four levels in order: (1) same model, different provider; (2) same model, different region; (3) different model, same family; (4) different model, different family.
- [ ] AC-2.3: The failover control mechanism must temporarily isolate persistently failing provider paths and reintroduce them safely using configurable thresholds and cooldown periods. Suggested defaults are provided in Appendix B.
- [ ] AC-2.4: Recovery traffic must be progressively reintroduced using a configurable canary strategy before full reinstatement. Suggested starting values are provided in Appendix B.
- [ ] AC-2.5: All failover events are logged with `model_attempted`, `failure_reason`, `failover_level`, and `final_model_used` fields.
- [ ] AC-2.6: An administrative endpoint allows operators to simulate provider failure for testing purposes without affecting production traffic.

---

### 4.3 Semantic Caching

**As a** cost optimisation lead,
**I want** the gateway to detect and serve semantically equivalent cached responses,
**So that** repeated or similar queries do not incur redundant LLM API costs.

**Acceptance Criteria:**
- [ ] AC-3.1: Every inbound request must be evaluated against prior requests using a semantic similarity method before routing to a provider. Vector embedding plus cosine similarity is a baseline recommendation (Appendix B).
- [ ] AC-3.2: A cache hit must be determined by a configurable semantic threshold, and cached responses must be returned within 50ms P95 under the validation profile in Section 11. A starting threshold of 0.95 is a baseline recommendation (Appendix B).
- [ ] AC-3.3: The response metadata includes `cache_hit: true | false` and, on a hit, `similarity_score` and `cache_age_seconds`.
- [ ] AC-3.4: The similarity threshold is configurable at runtime via the Configuration UI without requiring a service restart.
- [ ] AC-3.5: Cache hit rate reaches >30% within 7 days of production traffic and >40% within 30 days.
- [ ] AC-3.6: False positive rate (semantically dissimilar responses served as cache hits) is validated at <0.1% on a standardised test corpus.
- [ ] AC-3.7: A cache management endpoint provides statistics including `total_entries`, `hit_rate`, `miss_rate`, and `estimated_cost_savings`.

---

### 4.4 Request Queuing & 429 Prevention

**As a** platform operations engineer,
**I want** the gateway to queue requests and pace them against provider rate limits,
**So that** the organisation never receives HTTP 429 errors from LLM providers.

**Acceptance Criteria:**
- [ ] AC-4.1: Requests that would exceed provider rate limits are placed in a priority queue rather than rejected, with the client receiving a `202 Queued` response with an estimated wait time.
- [ ] AC-4.2: The queue implements priority ordering: Enterprise > Pro > Basic > Free tier requests.
- [ ] AC-4.3: Queue consumers scale automatically based on queue depth, with scale-up triggered within 60 seconds of the queue exceeding a configurable depth threshold.
- [ ] AC-4.4: Queue processing latency (P95 wait time from enqueue to dequeue) does not exceed 200ms under normal operating conditions.
- [ ] AC-4.5: The system maintains zero provider-side HTTP 429 errors over a 72-hour sustained load test.
- [ ] AC-4.6: A dead-letter path captures requests that exceed a configurable maximum queue wait time, with alerting and replayability. A 30-second default is a baseline recommendation (Appendix B).

---

### 4.5 Tier-Based Throttling

**As a** platform administrator,
**I want** to enforce per-user, per-tier rate limits across all API consumers,
**So that** high-volume or abusive users cannot degrade service quality for other users.

**Acceptance Criteria:**
- [ ] AC-5.1: Rate limits are enforced per API key with deterministic, testable per-tier quota behavior. Token bucket and the listed tier defaults are baseline recommendations (Appendix B); alternate approaches are acceptable if outcomes and SLAs are met.
- [ ] AC-5.2: Requests exceeding per-minute limits are queued (not rejected) and retried within the same minute. Requests exceeding daily quotas return `429 Quota Exceeded` with a `Retry-After` header.
- [ ] AC-5.3: Response headers include `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Reset` on every response.
- [ ] AC-5.4: Tier assignments can be changed by an administrator via the Configuration UI, taking effect within 30 seconds without a service restart.
- [ ] AC-5.5: Burst allowances per tier are configurable: Free (+5), Basic (+50), Pro (+200), Enterprise (custom).
- [ ] AC-5.6: Rate limit enforcement accuracy is validated at 100% across a standardised test suite covering all four tiers and burst scenarios.
- [ ] AC-5.7: When a user's daily quota consumption reaches 80% and again at 100%, the system sends a notification to the registered contact for that API key (via email or a configurable webhook). The notification must include remaining quota, reset time, and current tier.

---

### 4.6 Routing Configuration UI

**As a** non-technical platform administrator,
**I want** a web-based interface for managing routing rules, model configurations, and user tiers,
**So that** I can modify gateway behaviour without writing code or redeploying services.

**Acceptance Criteria:**
- [ ] AC-6.1: The UI provides a model catalog page listing all registered models with their capability scores, cost per 1K tokens, active/inactive status, and a toggle to enable or disable each model.
- [ ] AC-6.2: The UI provides a failover chain visualisation where administrators can drag-and-drop models to reorder the failover priority, with changes taking effect in the gateway within 30 seconds of saving.
- [ ] AC-6.3: The UI provides a similarity threshold slider (range: 0.70–0.99) for the semantic cache, with the new threshold applied to subsequent requests without a restart.
- [ ] AC-6.4: The UI provides a user management page where administrators can view all API keys, assign or change user tiers, and generate new API keys.
- [ ] AC-6.5: All configuration changes are logged with the operator identity, timestamp, previous value, and new value in an audit trail accessible from the UI.
- [ ] AC-6.6: The UI loads in under 2 seconds on a standard corporate network connection and is fully functional on screen widths from 1280px upwards.
- [ ] AC-6.7: The UI provides a user-facing usage panel — accessible per API key — showing requests made today and this month, tokens consumed, estimated cost incurred, remaining daily and monthly quota, and the user's current tier and rate limits. All figures must be accurate within a 30-second lag of real usage.

---

### 4.7 Analytics Dashboard

**As a** business stakeholder or engineering manager,
**I want** a real-time analytics dashboard showing platform usage, cost, and performance metrics,
**So that** I can make informed decisions about model selection, tier pricing, and infrastructure investment.

**Acceptance Criteria:**
- [ ] AC-7.1: The dashboard displays the following live KPI cards, updating every 5 seconds: Total Requests (today), Cache Hit Rate (%), Average Latency (ms), Estimated Cost (today, USD), Active Models, Error Rate (%).
- [ ] AC-7.2: A model distribution chart (pie or donut) shows the percentage of requests handled by each model over a selectable time window (last 1h, 24h, 7d, 30d).
- [ ] AC-7.3: A request volume time-series chart shows requests per minute for the selected time window with P50, P95, and P99 latency overlaid.
- [ ] AC-7.4: A cost analytics panel breaks down spend by model, provider, and user tier for the selected time window.
- [ ] AC-7.5: The dashboard loads in under 3 seconds and all charts render with accurate data validated against raw database counts (100% accuracy).
- [ ] AC-7.6: The dashboard supports export of the currently displayed metrics for the selected time window in at minimum two formats: CSV (required) and PDF (required).
- [ ] AC-7.7: The dashboard provides a configurable alerting panel where administrators can define threshold-based alerts on any displayed KPI (e.g., error rate exceeds 1%, cache hit rate drops below 20%, P95 latency exceeds 1,500ms). Alerts must support at minimum email and in-app notification delivery.
- [ ] AC-7.8: Alerts defined in AC-7.7 are delivered within 60 seconds of the threshold condition being detected. Each notification includes the metric name, threshold breached, current value, timestamp, and a direct link to the relevant dashboard panel.
- [ ] AC-7.9: The dashboard includes a cost savings summary panel showing: total estimated savings to date from semantic caching (calculated as avoided LLM calls × average cost per avoided call), savings from intelligent routing to lower-cost models, and a combined percentage cost reduction figure against a baseline of all requests routed to the most expensive available provider.

---

### 4.8 Conversational Analytics Chat Interface

**As a** business analyst or engineering manager,
**I want** to ask questions about platform usage in plain English and receive structured answers with charts,
**So that** I can extract insights from analytics data without writing SQL or navigating complex dashboards.

**Acceptance Criteria:**
- [ ] AC-8.1: The chat interface accepts free-text questions and returns a natural language answer, the query used, and a relevant chart (bar, line, or pie) within 3 seconds for standard queries.
- [ ] AC-8.2: The system correctly interprets and responds to at least the following query intents: usage volume, cost breakdown, latency comparison, cache performance, failover frequency, and top users.
- [ ] AC-8.3: Data returned in chat responses is validated at 100% accuracy against direct database queries for the same parameters.
- [ ] AC-8.4: The interface maintains conversational context across at least 3 follow-up questions within a single session (e.g., "Show me cost by model" → "Now filter to last week" → "Which was cheapest?").
- [ ] AC-8.5: Pre-loaded example question buttons are available covering at least 5 distinct query intents, each executable with a single click.
- [ ] AC-8.6: Natural language understanding accuracy (correct intent classification) is validated at >90% across a standardised test set of 30 diverse queries.

---

## 5. Technical Requirements

> **Agent Skill Applied:** System Architect
> All requirements in this section are derived from the problem statement and business context set out in Sections 1–3. They express **what the system must achieve and what constraints it must satisfy** — not how it must be implemented. Proposing teams have full latitude to choose their implementation approach provided all constraints are met and justified deviations are declared in the Deviation Register (Section 7.1).

---

### 5.1 Architecture Requirements

The proposed architecture must satisfy the following structural constraints:

- **Layered Architecture:** The system must decompose into distinct, independently deployable functional layers covering at minimum: request handling and routing, semantic caching, queue and rate limiting, LLM provider integration, configuration management, and analytics and reporting. Each layer must have a well-defined responsibility and must not share its internal data store directly with another layer.

- **Stateless Request Handling:** The component that handles inbound API requests must be stateless. All mutable state (cache entries, rate limit counters, queue state, routing configuration) must be externalised to dedicated persistence or messaging services. This is required to enable horizontal scaling without session affinity.

- **Provider Abstraction:** All LLM provider integrations must sit behind a common abstraction boundary. Adding a new LLM provider must not require changes to the routing or caching layers. The provider integration layer must normalise differences in authentication, request format, response format, and error codes across providers.

- **Loose Coupling:** Layers must communicate via well-defined APIs or asynchronous messaging. No layer may read directly from another layer's data store.

- **Horizontal Scalability:** All backend services must be designed to scale horizontally (adding instances behind a load balancer) without downtime or data loss.

- **Container-First Deployment:** All services must be containerised and deployable via a container orchestration platform. A working local development environment must be provided.

- **Configuration Without Redeployment:** Routing rules, model priorities, failover chains, similarity thresholds, and user tier assignments must all be changeable at runtime through the Configuration UI without restarting any service.

**Required Proposal Artefact:** Proposals must include a system architecture diagram illustrating all layers, their interactions, external provider integrations, and infrastructure components.

---

### 5.2 Technology Stack Requirements

Proposing teams are free to choose their technology stack. The following constraints apply:

#### Mandatory Technology Categories

| Category | Constraint | Rationale |
|---|---|---|
| **Relational Database** | Must use PostgreSQL | Required for compatibility with existing organisational data tooling and operational runbooks |
| **In-Memory Cache / State Store** | Must use Redis | Required for compatibility with existing infrastructure and operational expertise |
| **Vector Similarity Store** | Must support cosine similarity search at scale; proposing team to select and justify | Core to semantic caching correctness |
| **Container Orchestration** | Must deploy to Kubernetes (any managed provider) | Organisational standard for production workloads |
| **Monitoring** | Must expose Prometheus-compatible metrics; must include a Grafana dashboard | Organisational observability standard |
| **Distributed Tracing** | Must instrument with OpenTelemetry | Required for cross-service latency attribution |
| **Logging** | Must ship structured logs to a centralised log aggregation system | Required for incident response |
| **Secret Management** | All credentials and API keys must be managed via a dedicated secrets manager; no secrets committed to source control or stored in environment files | Security requirement |

#### Recommended (No Constraint)

The following categories carry no mandatory technology requirement. Proposing teams should select and justify their choice:

- API framework (backend)
- Frontend framework
- UI component and charting libraries
- Queue / messaging system
- Time-series database (if used separately from the relational store)
- Embedding model for semantic caching

#### Deviation Policy

Any deviation from a mandatory constraint must be declared in the Deviation Register (Section 7.1) with a written technical justification. Deviations will be evaluated by the Review Panel but are not automatically disqualifying.

---

### 5.3 API Contract Requirements

The gateway must expose a well-defined, versioned HTTP API. The following obligations apply to the API contract:

#### Primary Completion Endpoint

The gateway must expose a chat completion endpoint that:

- Is versioned (e.g., `/v1/...`) to allow future non-breaking evolution
- Accepts an API key for authentication on every request
- Accepts the following NFR hint headers on every request:
  - A latency preference header (`low | medium | high`)
  - A cost preference header (`low | medium | high`)
  - An accuracy preference header (`standard | high | critical`)
- Accepts optional model preference, context window, and streaming preference hints
- Returns a response that includes, at minimum:
  - The model and provider that served the request
  - The token usage for the request (prompt, completion, total)
  - A metadata block containing: whether the response was a cache hit, end-to-end latency, estimated cost, number of failover attempts, the model selection reason, and the model and provider used
- Returns `202 Queued` with an estimated wait time when the request has been accepted into the queue rather than immediately processed

#### Mandatory Asynchronous Queue Contract

When `202 Queued` is returned, the API contract must include:

- A stable `queue_id` for request tracking
- A `status_url` for polling queue state
- A `retry_after_seconds` hint
- An idempotency mechanism (`Idempotency-Key` header or equivalent) so client retries do not create duplicate queued jobs

Queue state must expose at least: `queued`, `processing`, `completed`, `failed`, `expired`, `dead_lettered`.

The contract must also define:

- Maximum queue residence time and expiry semantics
- Behavior for expired jobs (including dead-letter location and replay policy)
- Status retention duration after completion/failure
- Error model for invalid/unknown `queue_id`

#### Required Management and Observability Endpoints

The API must expose endpoints covering the following functional areas. Proposing teams define the exact paths and schemas, which must be documented in the OpenAPI specification delivered as part of the final submission:

| Area | Required Operations |
|---|---|
| **Health** | System health check returning the status of all subsystems |
| **Semantic Cache** | Retrieve cache statistics (hit rate, miss rate, entry count, estimated cost savings); invalidate cache entries by pattern or identifier |
| **Analytics** | Retrieve aggregated metrics for dashboard consumption; accept a natural language query and return a structured analytics response with chart data |
| **Model Configuration** | List all registered models with their status and capability metadata; update model configuration |
| **Routing Configuration** | Retrieve current routing rules and failover chain; update routing configuration |
| **User Management** | List users and their tier and quota status; create a user and generate an API key; change a user's tier |
| **Failover Testing** | Simulate a model or provider failure for testing purposes without affecting live traffic |

#### API Documentation Obligation

A complete OpenAPI specification covering all endpoints must be delivered as part of the Phase 5 submission. It must document all request parameters, required headers, response schemas, and error codes.

---

### 5.4 Data Requirements

The system must persist and serve data sufficient to meet all functional requirements. The following obligations define **what must be captured and what must be queryable** — proposing teams are free to determine the appropriate data model, storage engines, and partitioning strategy.

#### 5.4.1 Per-Request Data

Every request processed by the gateway must result in a persisted record capturing at minimum:

- A unique request identifier
- The user or API key that made the request
- The timestamp of the request
- The model and provider that served the request (including any failover chain traversed)
- Token counts (prompt, completion, total) and estimated cost in USD
- End-to-end latency in milliseconds
- Whether the response was served from cache
- The final status of the request (success, error, timeout, queued)
- The NFR hint values provided on the request
- The number of failover attempts made

This data must be queryable for time-series aggregation (e.g., requests per minute, cost per hour), dimensional breakdown (by model, provider, user tier), and cache effectiveness analysis.

#### 5.4.2 Model Registry Data

The system must maintain a registry of all configured LLM models capturing at minimum:

- A unique model identifier
- The provider and model family
- Cost per token (input and output)
- Typical latency characteristics
- Supported context window sizes
- Capability flags (streaming, function calling, etc.)
- Active/inactive status

This data must be readable by the routing engine at request time with latency low enough to not materially affect gateway overhead (well under 10ms).

#### 5.4.3 User and Tier Data

The system must maintain user records capturing at minimum:

- A unique user identifier
- The user's assigned tier (Free / Basic / Pro / Enterprise)
- The user's API key (stored as a one-way hash — never in plaintext)
- Current usage counters (daily and monthly request counts)
- Quota limits and quota reset schedule
- Active/inactive status

Tier changes must propagate to rate limit enforcement within 30 seconds.

#### 5.4.4 Routing and Configuration Data

All routing rules, failover chains, model priorities, and similarity thresholds must be persisted in a durable store and read by the gateway at runtime. Configuration changes made through the UI must take effect without a service restart.

#### 5.4.5 Audit Trail Data

Every configuration change made through the UI or API must be recorded with the operator identity, timestamp, the previous value, and the new value. The audit trail must be accessible via the UI.

#### 5.4.6 Semantic Cache Data

The semantic cache must store, for each cached entry, at minimum:

- The vector embedding of the original prompt
- The cached response
- The model that produced the response
- Token counts and cost metadata for reporting estimated savings
- Timestamps for creation and last access
- A hit counter for cache effectiveness reporting
- A TTL or expiry mechanism to prevent stale entries from being served indefinitely

#### 5.4.7 Operational State Data

The system must maintain live operational state covering:

- Rate limit state per user, updated in real time
- Queue state for each priority tier
- Circuit breaker state per provider and region (open / half-open / closed, failure count, cooldown expiry)
- Provider health history (availability, latency samples, error rate)

This state must be externalised from the stateless gateway layer (per Section 5.1) and must survive a gateway instance restart.

---

### 5.5 Security & Compliance Requirements

| Requirement | Specification |
|---|---|
| **Authentication** | API key authentication required on all gateway endpoints; JWT-based session authentication for the Configuration UI; OAuth 2.0 SSO integration optional for v1 |
| **Authorisation** | Role-based access control with at minimum three roles: `user` (gateway API access), `admin` (full configuration and user management access), `read-only` (analytics and configuration read access) |
| **Encryption in Transit** | TLS 1.3 mandatory for all external and internal service-to-service communication |
| **Encryption at Rest** | All database storage must use AES-256 encryption; API keys must be stored as one-way cryptographic hashes only |
| **API Key Management** | API keys must be rotatable and revocable without a service restart; key expiry must be configurable |
| **Secret Management** | All provider credentials, database passwords, and internal service secrets must be managed via a dedicated secrets manager; no secrets may appear in source code, container images, or committed environment files |
| **Input Validation** | All inbound request inputs must be validated and sanitised; the system must be protected against injection attacks and cross-site scripting |
| **Audit Logging** | All API calls, configuration changes, and administrative actions must be logged with the authenticated user identity, timestamp, and a summary of the action and affected resource |
| **Vulnerability Baseline** | Zero critical or high-severity vulnerabilities at point of delivery, validated by an automated static analysis security scan |
| **Data Privacy** | Prompt content must not be stored in plaintext in operational logs; any caching of prompt content must apply appropriate access controls |

---

### 5.6 Performance SLA Requirements

The delivered system must meet the following performance targets, validated under load testing conditions documented in the proposal:

| Metric | Target |
|---|---|
| API Latency — Cached Response (P95) | < 500ms |
| API Latency — Uncached Response (P95) | < 2,000ms |
| Gateway Processing Overhead (excl. LLM call) | < 100ms |
| Throughput | > 10,000 requests per second |
| Cache Lookup Latency (P95) | < 50ms |
| Failover Execution Time | < 500ms |
| Queue Processing Latency (P95) | < 200ms |
| System Availability | > 99.95% |
| Error Rate | < 0.1% |
| Auto-Scale Response Time | < 2 minutes from trigger to additional capacity available |
| Configuration Change Propagation | < 30 seconds from save to enforcement |

Proposals must describe the load testing methodology and tooling that will be used to validate each target.

---

### 5.7 LLM Provider Integration Requirements

#### 5.7.1 Minimum Required Provider Integrations (v1 Delivery)

The gateway must support live integration with a minimum of three enterprise-grade LLM providers and must demonstrate:

- Multi-provider failover capability
- Multi-region failover capability for at least one provider
- At least one model profile optimized for each of: low latency, low cost, and high quality
- A documented process for adding/removing providers without routing-layer refactoring

The following provider/model list is a baseline recommendation (non-binding) and is reproduced in Appendix B:

| Provider | Example Models |
|---|---|
| OpenAI | GPT-4, GPT-4-Turbo, GPT-3.5-Turbo |
| Anthropic | Claude 3 Opus, Claude 3 Sonnet, Claude 3 Haiku |
| Google AI | Gemini Pro, Gemini Ultra |
| Azure OpenAI | GPT-4, GPT-4-Turbo (via Azure endpoint) |

Proposals may include additional providers (e.g., AWS Bedrock, Cohere, Hugging Face Inference API) as optional enhancements.

#### 5.7.2 Provider Abstraction Interface

All provider integrations must be implemented behind a common abstraction interface. This interface must support at minimum the following operations:

- **Complete:** Accept a normalised message list and parameters; return a normalised completion response
- **Embed:** Accept a text input; return a vector embedding
- **Health Check:** Return the provider's current availability status and a latency sample
- **Cost Estimate:** Given prompt and completion token counts, return an estimated cost in USD

The interface must normalise all provider-specific authentication, request formatting, response parsing, and error handling. The routing engine must interact only with the abstraction — never with provider-specific code directly.

#### 5.7.3 NFR-to-Model Mapping Obligation

The system must implement a configurable mapping from NFR hint combinations to a ranked list of models (primary + fallbacks). The mapping must cover at minimum:

- Low latency preference combinations
- Low cost preference combinations
- High accuracy preference combinations
- Large context window requirements
- Streaming-required requests

The mapping must be configurable through the Configuration UI without a code change or service restart.

---

## 6. Evaluation Criteria

> This section is reproduced verbatim from `LLM_Gateway_Architecture_Review_Process.md` v1.0.
> All proposals and delivered implementations will be scored against these criteria by the Review Panel.

### 6.1 Scoring Framework

| Category | Weight |
|---|---|
| Intelligent Routing & Failover | **25%** |
| Semantic Caching & Cost Optimization | **20%** |
| Performance & Scalability | **20%** |
| Rate Limiting & Queue Management | **15%** |
| Analytics & Conversational Interface | **10%** |
| Security & Implementation Quality | **10%** |
| **Architect Role Performance** | **Qualitative** |
| **Total** | **100%** |

---

#### 6.1.1 Intelligent Routing & Failover (25%)

**NFR-Based Model Selection (10%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | 100% NFR parsing, <5ms selection, >98% accuracy |
| 4 — Excellent | 100% NFR parsing, <10ms selection, >95% accuracy |
| 3 — Good | >99% parsing, <15ms selection, >90% accuracy |
| 2 — Needs Improvement | <99% parsing or >15ms selection |
| 1 — Unsatisfactory | Significant parsing failures or poor accuracy |

**Multi-Level Failover (8%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | <300ms failover, 100% success, intelligent recovery |
| 4 — Excellent | <500ms failover, >99.9% success |
| 3 — Good | <1s failover, >99% success |
| 2 — Needs Improvement | >1s failover or failures |
| 1 — Unsatisfactory | Failover unreliable or missing levels |

**Routing Configuration (7%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | Intuitive UI, flexible rules, powerful A/B and advanced features |
| 4 — Excellent | Good UI, flexible rules |
| 3 — Good | Functional UI, basic rules |
| 2 — Needs Improvement | Complex or limited configuration |
| 1 — Unsatisfactory | Poor configuration capabilities |

---

#### 6.1.2 Semantic Caching & Cost Optimization (20%)

**Cache Effectiveness (10%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | >50% hit rate, <30ms lookup, 0% false positives |
| 4 — Excellent | >40% hit rate, <50ms lookup, <0.1% false positives |
| 3 — Good | >30% hit rate, <100ms lookup, <0.5% false positives |
| 2 — Needs Improvement | <30% hit rate or slow lookups |
| 1 — Unsatisfactory | Poor caching effectiveness |

**Cost Savings (10%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | >60% cost reduction, accurate tracking, clear ROI |
| 4 — Excellent | >45% cost reduction, accurate tracking |
| 3 — Good | >30% cost reduction, adequate tracking |
| 2 — Needs Improvement | <30% cost reduction |
| 1 — Unsatisfactory | Minimal or unclear cost savings |

---

#### 6.1.3 Performance & Scalability (20%)

**API Performance (8%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | P95 <300ms cached, <1.5s uncached, >15K RPS |
| 4 — Excellent | P95 <500ms cached, <2s uncached, >10K RPS |
| 3 — Good | P95 <800ms cached, <3s uncached, >5K RPS |
| 2 — Needs Improvement | Exceeds latency targets |
| 1 — Unsatisfactory | Poor performance affecting usability |

**Scalability (7%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | Seamless auto-scaling, linear performance at scale |
| 4 — Excellent | Good auto-scaling, <10% performance degradation at scale |
| 3 — Good | Functional auto-scaling, acceptable degradation |
| 2 — Needs Improvement | Slow or limited scaling |
| 1 — Unsatisfactory | Cannot scale to requirements |

**Reliability (5%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | >99.99% uptime, <0.01% errors |
| 4 — Excellent | >99.95% uptime, <0.1% errors |
| 3 — Good | >99.9% uptime, <0.5% errors |
| 2 — Needs Improvement | <99.9% uptime or high errors |
| 1 — Unsatisfactory | Unreliable system |

---

#### 6.1.4 Rate Limiting & Queue Management (15%)

**Rate Limiting Effectiveness (8%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | 100% accurate, 0 provider 429s, excellent burst handling |
| 4 — Excellent | 100% accurate, <5 provider 429s per day |
| 3 — Good | >99% accurate, <20 provider 429s per day |
| 2 — Needs Improvement | Rate limiting issues |
| 1 — Unsatisfactory | Frequent 429 errors or inaccurate limiting |

**Queue Performance (7%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | <100ms P95 queue wait, excellent fairness, no overflows |
| 4 — Excellent | <200ms P95 queue wait, good fairness |
| 3 — Good | <500ms P95 queue wait, acceptable fairness |
| 2 — Needs Improvement | Slow queue processing |
| 1 — Unsatisfactory | Queue bottlenecks or failures |

---

#### 6.1.5 Analytics & Conversational Interface (10%)

**Analytics Dashboard (5%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | 100% data accuracy, <2s load, powerful features and export |
| 4 — Excellent | 100% data accuracy, <3s load, good features |
| 3 — Good | >99% data accuracy, <5s load |
| 2 — Needs Improvement | Accuracy or performance issues |
| 1 — Unsatisfactory | Unreliable analytics |

**Conversational Interface (5%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | >95% NLU accuracy, insightful responses with charts, <2s |
| 4 — Excellent | >90% NLU accuracy, accurate responses, <3s |
| 3 — Good | >85% NLU accuracy, mostly accurate responses, <5s |
| 2 — Needs Improvement | Poor query understanding or slow responses |
| 1 — Unsatisfactory | Unusable conversational interface |

---

#### 6.1.6 Security & Implementation Quality (10%)

**Security (5%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | Zero vulnerabilities, comprehensive security posture |
| 4 — Excellent | Minor low-severity findings only |
| 3 — Good | Some medium-severity findings with remediation plan |
| 2 — Needs Improvement | High-severity findings present |
| 1 — Unsatisfactory | Critical vulnerabilities present |

**Code Quality (3%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | >90% test coverage, excellent maintainability and documentation |
| 4 — Excellent | >80% test coverage, good maintainability |
| 3 — Good | >70% test coverage, acceptable maintainability |
| 2 — Needs Improvement | <70% test coverage |
| 1 — Unsatisfactory | Poor code quality |

**Documentation (2%)**

| Score | Criteria |
|---|---|
| 5 — Outstanding | >95% complete, excellent clarity across all artefacts |
| 4 — Excellent | >90% complete, good clarity |
| 3 — Good | >80% complete |
| 2 — Needs Improvement | <80% complete |
| 1 — Unsatisfactory | Poor or missing documentation |

---

### 6.2 Architect Role Assessment (Qualitative)

Each proposed team must demonstrate how their architecture addresses the following 10 architect roles. The Review Panel will assess each role on a 1–5 scale as a qualitative overlay to the weighted scores above.

| Role | Assessment Focus |
|---|---|
| 1 — AI Platform Strategist & Visionary (10%) | Multi-LLM strategy, cost optimisation vision, platform roadmap |
| 2 — Intelligent Routing Architect (12%) | NFR-based selection algorithm, failover design, configurability |
| 3 — Performance Optimisation Architect (12%) | Semantic caching design, latency optimisation, throughput |
| 4 — Scalability & Resilience Architect (10%) | Auto-scaling design, queue management, circuit breaker |
| 5 — Data Architect for AI Systems (8%) | Data model design, time-series architecture, vector store design |
| 6 — Integration Architect (8%) | Multi-provider integration, abstraction layer, API design |
| 7 — Security & Compliance Architect (8%) | Auth/authorisation, encryption, audit logging |
| 8 — Analytics & Observability Architect (10%) | Dashboard design, conversational interface, monitoring |
| 9 — User Experience Architect (8%) | Configuration UI, dashboard usability, API developer experience |
| 10 — Technical Leader & Communicator (8%) | Documentation completeness, knowledge transfer, decision rationale |

---

### 6.3 Review Process & Timeline

| Activity | Date |
|---|---|
| RFP Issued | August 27, 2026 |
| Proposal Submission Deadline | September 17, 2026 |
| Proposal Review & Shortlisting | September 18–22, 2026 |
| Team Presentations (shortlisted) | September 24, 2026 |
| Selection Decision Communicated | September 25, 2026 |
| Engagement Start Date | October 1, 2026 |
| Phase 1 Milestone Review | October 30, 2026 |
| Phase 2 Milestone Review | November 27, 2026 |
| Phase 3 Milestone Review | December 25, 2026 |
| Phase 4 Milestone Review | January 22, 2027 |
| Final Delivery & Architecture Review | February 19, 2027 |

---

## 7. Proposal Submission Requirements

### 7.1 Required Proposal Sections

All proposals must include the following sections. Proposals missing any required section will be deemed non-compliant and will not be evaluated.

| # | Required Section | Description |
|---|---|---|
| 1 | **Executive Summary** | 1-page summary of the team's approach and key differentiators |
| 2 | **Team Composition** | Names, roles, and relevant experience for every team member |
| 3 | **Technical Approach** | System architecture diagram, technology stack choices with written justification for all choices, including justification for any deviations from Section 5.2 mandatory constraints |
| 4 | **Phase-by-Phase Delivery Plan** | Gantt chart or timeline with resource allocation per phase and per team member |
| 5 | **Proof of Concept** | Working demonstration of at least the Phase 1 deliverables (core gateway + NFR routing) |
| 6 | **Risk Register** | Minimum 5 identified risks with likelihood, impact, and mitigation strategy |
| 7 | **Effort Estimate** | Engineering effort in person-weeks per phase, broken down by role |
| 8 | **Deviation Register** | List of any departures from Section 5 mandatory constraints, each with written technical justification |
| 9 | **Compliance Checklist** | Self-assessment against all 6 scoring categories from Section 6, with evidence references |
| 10 | **Load Testing Plan** | Methodology, tooling, and scenarios that will be used to validate the performance SLAs in Section 5.6 |

### 7.2 Submission Format

- **Format:** Single Markdown document (`proposal-{team-name}.md`) or PDF
- **Maximum Length:** 30 pages (excluding appendices and architecture diagrams)
- **Diagrams:** Architecture diagram must be included inline or as a clearly labelled appendix
- **Submission Method:** Submit via the designated procurement portal referenced in the bidder invitation pack
- **Deadline:** September 17, 2026, 17:00 local time. Late submissions will not be accepted.

### 7.3 Questions & Clarifications

All questions regarding this RFP must be submitted in writing to the Platform Engineering Procurement Desk by **September 7, 2026**. Answers will be circulated to all prospective proposing teams by September 10, 2026. No verbal clarifications will be binding.

---

## 8. Project Timeline & Milestones

### 8.1 20-Week Phased Delivery

```
Weeks  1– 4  │████████░░░░░░░░░░░░│  Phase 1: Core Gateway & Basic Routing
Weeks  5– 8  │░░░░░░░░████████░░░░│  Phase 2: Semantic Caching & Queue Mgmt
Weeks  9–12  │░░░░░░░░░░░░░░░░████│  Phase 3: Advanced Routing & Failover
Weeks 13–16  │████████░░░░░░░░░░░░│  Phase 4: Configuration UI & User Mgmt
Weeks 17–20  │░░░░░░░░████████░░░░│  Phase 5: Analytics & Conversational UI
```

### 8.2 Milestone Gates

Each milestone gate must be formally signed off by the Platform Engineering Lead before the next phase commences.

---

#### Phase 1 Gate — Week 4
**Entry Criteria:** Project scaffold committed to version control; development environment documented and reproducible.

| Deliverable | Acceptance Standard |
|---|---|
| Gateway scaffold with documented folder structure | All routes registered; service starts without errors |
| NFR header parser | 100% parsing accuracy on standardised test suite across all valid header value combinations |
| Model capability matrix | At least 3 providers × 3 models configured and queryable |
| Weighted scoring algorithm | Correct model selected for all documented NFR combinations in the mapping matrix |
| LLM provider integrations (minimum 3 providers) | All required providers return valid, normalised responses |
| API key authentication | Invalid keys return 401; valid keys return 200 |
| Relational database schema deployed | All required tables created with appropriate indexes; migrations documented |
| Health endpoint | Returns the status of all subsystems within 100ms |

**Sign-Off Criterion:** The primary completion endpoint, called with each NFR combination in the mapping matrix, selects the documented primary model and returns a valid LLM response with a complete metadata block.

---

#### Phase 2 Gate — Week 8
**Entry Criteria:** Phase 1 gate signed off.

| Deliverable | Acceptance Standard |
|---|---|
| Vector store operational | Collection created; embeddings insertable and queryable with cosine similarity |
| Semantic cache with similarity threshold | An identical prompt submitted a second time returns `cache_hit: true` within 50ms |
| Cache statistics endpoint | Returns accurate hit rate, miss rate, entry count, and estimated cost savings |
| Priority queue implemented | Higher-tier requests processed before lower-tier requests under concurrent load |
| Tier rate-limiting control | Correct limits enforced for all four tiers; burst allowances applied correctly |
| Auto-scaling queue consumers | Scale-up triggered within 60 seconds of queue depth threshold being exceeded |
| Failover chain (Levels 1 & 2 operational) | Simulated provider failure at Level 1 and Level 2 triggers automatic routing to the next option |

**Sign-Off Criterion:** An identical prompt submitted twice returns `cache_hit: true` on the second call. Rate limits are enforced correctly across all four tiers. Zero provider-side 429 errors are observed during a 30-minute sustained load test.

---

#### Phase 3 Gate — Week 12
**Entry Criteria:** Phase 2 gate signed off.

| Deliverable | Acceptance Standard |
|---|---|
| Full 4-level failover chain operational | All four failover levels tested under simulated failure conditions and outcomes documented |
| Circuit breaker | Opens after 5 consecutive provider failures; recovers automatically after configurable cooldown |
| Provider health monitoring | Periodic health checks running; provider status queryable via API |
| A/B testing framework | Traffic split configurable; per-variant metrics collected and reportable |
| Advanced routing rules engine | Rules evaluate and apply within 10ms of an inbound request |
| Failover simulation endpoint | Simulates model or provider failure in isolation without disrupting other live traffic |

**Sign-Off Criterion:** Simulated failures at all four failover levels each trigger the correct fallback path. Circuit breaker opens and recovers correctly under test conditions. An A/B split is configured and traffic distribution validated across 500 requests.

---

#### Phase 4 Gate — Week 16
**Entry Criteria:** Phase 3 gate signed off.

| Deliverable | Acceptance Standard |
|---|---|
| Web frontend deployed and accessible | All pages load within 2 seconds on a standard corporate network connection |
| Live KPI dashboard | KPI cards displaying accurate metrics, refreshing every 5 seconds |
| Routing configuration page | Failover order changeable via drag-and-drop; new order enforced in the gateway within 30 seconds of saving |
| Cache configuration page | Similarity threshold slider saves and is applied to subsequent requests without a service restart |
| User management page | Create user, generate API key, and assign tier — all functional and reflected immediately in rate limit enforcement |
| User usage panel | Per-API-key usage, cost, and quota visibility accurate within 30 seconds of real usage |
| Audit trail | Every configuration change logged with operator identity, timestamp, previous value, and new value; accessible via UI |

**Sign-Off Criterion:** An administrator changes the failover order via the UI; the next 10 requests route according to the new order. A new user is created via the UI with Pro tier; rate limits are immediately enforced at the Pro tier level. The user usage panel shows accurate quota consumption within 30 seconds.

---

#### Phase 5 Gate — Week 20 (Final Delivery)
**Entry Criteria:** Phase 4 gate signed off.

| Deliverable | Acceptance Standard |
|---|---|
| Analytics dashboard — all KPI cards | 100% data accuracy validated against raw database counts for the same time window |
| Model distribution chart | Accurate for 1h, 24h, 7d, and 30d time windows |
| Cost analytics panel | Breakdown by model, provider, and tier — validated against the request log |
| Cost savings summary panel | Caching savings, routing savings, and combined percentage reduction figure — validated against request log |
| Dashboard alerting | At least 3 configurable threshold alerts defined, triggered under test conditions, and delivered within 60 seconds |
| Dashboard export | CSV and PDF export produce accurate output matching on-screen data for the same time window |
| Conversational analytics interface | All 6 required query intents return correct answers with an appropriate chart within 3 seconds |
| Natural language query translation | Generated queries are valid and return results that match direct database queries for the same parameters |
| Multi-turn conversation | Three sequential follow-up questions correctly maintain session context |
| Local development environment | Startup script launches all services; health endpoint returns 200 for all subsystems |
| Full test suite | >80% code coverage; all integration tests passing |
| OpenAPI specification | Complete; covers all endpoints, request parameters, response schemas, error codes, and at least one working code sample per endpoint |
| User onboarding guide | Covers: generating an API key, making a first request, reading the metadata response, and interpreting the analytics dashboard |
| Architecture documentation | Up-to-date architecture diagram and architecture decision log covering all major design choices |
| Runbook | Deployment, rollback, and incident response procedures documented |

**Sign-Off Criterion:** Full architecture review conducted against the criteria in Section 6. A minimum weighted average score of 3.5 / 5.0 is required for formal acceptance. Scores below 3.5 trigger a 4-week remediation period before re-review.

---

## 9. Terms & Conditions

### 9.1 Proposal Validity

Submitted proposals are binding for 30 calendar days from the submission deadline. The issuing organisation reserves the right to commence negotiations with any proposing team within this period.

### 9.2 Confidentiality

All information contained in this RFP, and all information disclosed to proposing teams during the clarification process, is classified as **Confidential — Vendor NDA Required**. Proposing teams must not disclose RFP contents or any clarification responses to parties outside their proposed team without prior written consent from the issuing organisation.

### 9.3 Right to Reject

The issuing organisation reserves the right to:
- Reject any or all proposals at its sole discretion
- Cancel this RFP at any time without incurring any liability
- Accept a proposal that is not the highest-scoring if other factors (e.g., team availability, risk profile) warrant it
- Request a Best and Final Offer (BAFO) from any shortlisted team

### 9.4 Intellectual Property

All code, documentation, architecture artefacts, and deliverables produced during this engagement shall be the sole intellectual property of the issuing organisation. Proposing teams must ensure that no third-party licensed material is incorporated without appropriate rights.

### 9.5 Governance & Escalation

| Tier | Issue Type | Owner | Response Time |
|---|---|---|---|
| 1 | Clarification questions, minor scope queries | Platform Engineering Lead | 2 business days |
| 2 | Scope disputes, milestone gate disagreements | Engineering Director | 5 business days |
| 3 | Contractual or IP disputes | Legal & Compliance | 10 business days |

All escalations must be submitted in writing. Verbal escalations will not be acted upon.

### 9.6 Amendments

Any amendments to this RFP will be issued in writing and circulated to all registered proposing teams. The version number will be incremented and the issue date updated on the cover page. Proposing teams are responsible for ensuring they are responding to the latest version.

---

## 10. Delivery Governance & Day-2 Operations

### 10.1 Governance Model

Delivery governance is mandatory and must include:

- Weekly steering meeting (scope, risk, dependency review)
- Weekly architecture checkpoint (design decisions and ADR updates)
- Fortnightly security and compliance checkpoint
- Milestone gate reviews as defined in Section 8

All design and scope decisions must be captured in a decision log with owner, date, rationale, and downstream impact.

### 10.2 RACI (Minimum Required)

| Activity | Delivery Lead | Platform Engineering Lead | Security Lead | SRE Lead | Product Owner |
|---|---|---|---|---|---|
| Scope baseline and milestone planning | R | A | C | C | C |
| Architecture decisions | R | A | C | C | I |
| Security controls and exceptions | C | A | R | C | I |
| Release readiness and go-live | R | A | C | R | C |
| Incident response during delivery | R | A | C | R | I |
| Post-go-live ownership transition | R | A | C | R | C |

**Legend:** R = Responsible, A = Accountable, C = Consulted, I = Informed.

### 10.3 Change Control

Any change to scope, SLA targets, or mandatory requirements must follow a written change control process:

1. Submit change request with business and technical impact.
2. Assess impact on timeline, risk, and acceptance criteria.
3. Approve or reject in steering forum.
4. Update RFP addendum, milestone criteria, and traceability matrix.

No milestone gate criteria may be changed without written approval by the Platform Engineering Lead.

### 10.4 Day-2 Operations Requirements

Proposals must define post-delivery operating ownership covering:

- On-call model and handoff
- Incident severity model and response SLAs
- Release/patch cadence and emergency patch path
- Backup and restore testing cadence
- Runbook ownership and update cadence

Minimum incident response expectations:

| Severity | Example | Initial Response | Mitigation Target |
|---|---|---|---|
| Sev-1 | Full gateway outage / widespread failed requests | 15 minutes | 2 hours |
| Sev-2 | Major degradation (latency/error breach) | 30 minutes | 4 hours |
| Sev-3 | Partial feature impact | 4 hours | 2 business days |

---

## 11. Performance Validation Protocol

All SLA claims in Sections 4, 5.6, and 8 must be validated under a shared protocol so proposals are directly comparable.

### 11.1 Mandatory Test Profile

The load validation profile must include:

- Warm-cache and cold-cache runs
- Mixed traffic shape: 70% standard completions, 20% cache-eligible repeats/near-repeats, 10% adverse/failover-triggering scenarios
- Tier mix: Free 20%, Basic 35%, Pro 30%, Enterprise 15%
- Concurrency ramp with steady-state hold (minimum 30 minutes at target RPS)
- Provider impairment scenarios for failover validation

### 11.2 Payload Classes

| Class | Prompt Size | Context | Expected Use |
|---|---|---|---|
| S | <1K tokens | short | chat/assistant prompts |
| M | 1K-8K tokens | medium | analysis and summarization |
| L | >8K tokens | long | large-context tasks |

All reported SLA metrics must be broken down by payload class.

### 11.3 Measurement Rules

- P95 and P99 must be computed from end-to-end request timing.
- Queue latency must be measured from enqueue timestamp to processing start.
- Failover timing must be measured from first provider failure detection to successful fallback dispatch.
- Results must include confidence intervals and sample counts.

### 11.4 Evidence Package

Proposals must define how they will provide:

- Raw benchmark outputs
- Reproducible load scripts/configuration
- Environment specification for reruns
- Dashboard screenshots linked to raw metric sources

---

## 12. Data Governance, Retention & Privacy

### 12.1 Data Classification and Retention

| Data Class | Examples | Minimum Retention | Maximum Retention | Notes |
|---|---|---|---|---|
| Operational request metadata | timestamps, model/provider used, latency, token usage | 90 days | 400 days | No plaintext sensitive prompt content in operational logs |
| Audit logs | config changes, admin actions | 365 days | 730 days | Immutable, tamper-evident |
| Queue operational state | queued/processing/failure states | 7 days | 30 days | Includes dead-letter records |
| Analytics aggregates | daily/hourly rollups | 365 days | 3 years | Aggregated, non-sensitive form preferred |
| Semantic cache entries | embeddings, cached outputs, cache metadata | 1 day | 30 days | TTL-driven with policy control |

### 12.2 Privacy Controls

Mandatory controls:

- Redaction of secrets and direct identifiers from logs
- Access control by least privilege for analytics and admin data
- Encryption in transit and at rest
- Controlled access to cached content and prompt-derived artifacts

### 12.3 Deletion and Right-to-Remove

The implementation must support policy-based deletion for:

- API-key scoped request metadata
- Cache entries by key/pattern/time range
- Analytics records in line with retention policies

Deletion operations must be auditable and include operator identity, timestamp, scope, and completion status.

### 12.4 Data Access Auditability

Read access to sensitive operational data must be auditable. Proposals must specify:

- Which roles can access which data class
- How access events are logged
- How anomalous access is detected and escalated

---

## 13. Commercial Normalization & Estimation Rules

### 13.1 Objective

All proposals must be submitted in a normalized format to support fair comparison across bidders.

### 13.2 Mandatory Estimation Template

Each proposal must provide:

- Person-weeks by phase and role
- Planned team size by phase
- Assumed allocation percentage by role
- Contingency percentage and rationale

### 13.3 Standard Assumptions

Unless explicitly justified otherwise, estimates must assume:

- 1 engineering week = 5 business days
- 80% effective delivery capacity (meetings/support/non-feature work accounted for)
- Shared environments and CI infrastructure already available
- If monetary costing is included, use the standard internal role-rate card approved by Platform Engineering Finance, or explicitly declare an alternate rate basis

Any deviation must be declared with rationale and impact.

### 13.4 Comparative Cost/Effort View

Provide a summary table:

| Metric | Value |
|---|---|
| Total person-weeks |  |
| Peak team size |  |
| Average team size |  |
| Estimated contingency (%) |  |
| Highest-risk phase |  |

### 13.5 Staffing and Risk Notes

Proposals must explicitly identify:

- Critical role dependencies (single points of failure)
- Required specialist availability windows
- Skills or hiring assumptions that materially affect delivery confidence

---

## Appendix A — Requirement Traceability Matrix

| Capability | Functional Requirement | Technical Anchor | Milestone Gate | Evaluation Category |
|---|---|---|---|---|
| NFR-based model auto-selection | 4.1 | 5.3, 5.7.3 | Phase 1 | 6.1.1 Intelligent Routing & Failover |
| Intelligent failover routing | 4.2 | 5.1, 5.7.2 | Phase 3 | 6.1.1 Intelligent Routing & Failover |
| Semantic caching | 4.3 | 5.4.6 | Phase 2 | 6.1.2 Semantic Caching & Cost Optimization |
| Request queuing & 429 prevention | 4.4 | 5.3 async contract, 5.4.7 | Phase 2 | 6.1.4 Rate Limiting & Queue Management |
| Tier-based throttling | 4.5 | 5.4.3, 5.4.7 | Phase 2 / 4 | 6.1.4 Rate Limiting & Queue Management |
| Routing configuration UI | 4.6 | 5.1 configuration constraints | Phase 4 | 6.2 UX / Technical leadership overlay |
| Analytics dashboard | 4.7 | 5.4.1, 5.4.5 | Phase 5 | 6.1.5 Analytics & Conversational Interface |
| Conversational analytics chat | 4.8 | 5.3 analytics endpoint obligations | Phase 5 | 6.1.5 Analytics & Conversational Interface |

---

## Appendix B — Baseline Recommendations (Non-binding)

The following details are guidance defaults intended to accelerate design convergence. Teams may propose alternatives if mandatory outcomes are met.

### B.1 Baseline Defaults

| Area | Baseline Recommendation |
|---|---|
| NFR scoring | Weighted matrix: latency 30%, cost 40%, accuracy 30% |
| Circuit breaker | Open after 5 consecutive failures; 60s cooldown |
| Recovery canary | 10% traffic reintroduction after cooldown |
| Semantic threshold | 0.95 starting threshold |
| Queue max wait | 30 seconds |
| Rate limiting pattern | Token bucket by API key |
| Tier seed limits | Free 10 req/min + 1K/day; Basic 100 req/min + 50K/day; Pro 500 req/min + 500K/day |

### B.2 Baseline Provider/Model Set

Suggested starting set for v1:

| Provider | Example Models |
|---|---|
| OpenAI | GPT-4, GPT-4-Turbo, GPT-3.5-Turbo |
| Anthropic | Claude 3 Opus, Claude 3 Sonnet, Claude 3 Haiku |
| Google AI | Gemini Pro, Gemini Ultra |
| Azure OpenAI | GPT-4, GPT-4-Turbo |

This list is non-binding and may be replaced with an equivalent or superior coverage strategy.

---

*Document prepared by: Platform Engineering Division*
*Document Reference: RFP-LLM-GW-2026-001*
*Version: 3.0 | Date: August 27, 2026*
*Classification: Confidential — Vendor NDA Required*
