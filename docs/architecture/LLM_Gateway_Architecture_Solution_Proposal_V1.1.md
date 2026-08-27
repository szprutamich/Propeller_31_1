# LLM Gateway Architecture & Solution Proposal

**Version:** 1.1  
**Date:** 2026-08-27  
**Previous version:** `LLM_Gateway_Architecture_Solution_Proposal_V1.0.md`  
**Status:** Proposed — Plan A complete  
**Source of truth:** `RFP-LLM-Gateway-V3.md`

---

## Change Log (V1.0 → V1.1)

| Change | Section | Driven by |
|---|---|---|
| Queue technology decision: RabbitMQ selected | §4.1, §6 | ADR-006; Q3 answer |
| Secrets manager: AWS Secrets Manager confirmed | §4.1 | Q8 answer |
| Deployment topology: AWS single-region, multi-AZ | §4.3 (new) | Q7 answer |
| API contract package linked | §5 | Plan A — A1 |
| Data contract package linked | §5 | Plan A — A2 |
| Security & privacy annex linked | §5 | Plan A — A4 |
| NFR traceability matrix linked | §5 | Plan A — A3 |
| §5 NFR/RFP coverage table expanded to reference controls | §5 | Gap analysis |
| ADR-006 added to ADR set | §6 | Plan A — A5 |
| Open issues / deferred items section added | §8 (new) | Evaluation gaps |

---

## 1. Purpose and Scope

This document defines the target architecture for the LLM Gateway Platform, aligned to the
RFP requirements (`RFP-LLM-Gateway-V3.md`) for:

- NFR-based model auto-selection
- Intelligent multi-level failover routing
- Semantic caching and cost optimisation
- Request queuing and tier-based throttling
- Runtime configuration UI (no restarts required)
- Analytics dashboard and conversational analytics interface

It defines a **POC-first implementation path** for early sprints, with explicit migration to
the production architecture. This version (V1.1) incorporates the Plan A contract and
specification artefacts produced following the V1.0 evaluation review.

---

## 2. Architecture Principles

1. **Layered and loosely coupled** — distinct independently deployable layers with explicit ownership boundaries; no cross-layer direct data store access.
2. **Stateless gateway tier** — all mutable state externalised to Redis, PostgreSQL, RabbitMQ, and Qdrant.
3. **Provider abstraction** — all LLM integrations behind a common `complete / embed / health / cost` interface; adding a provider does not modify the routing layer.
4. **Configuration at runtime** — routing rules, failover chains, similarity thresholds, and user tiers configurable via Config UI; propagated within 30 seconds, no pod restarts required.
5. **Security and observability by default** — TLS 1.3 everywhere, mTLS internal, AES-256 at rest, structured audit logs, OTel tracing, Prometheus metrics from Sprint 1.
6. **POC-first, production-intent** — sprints 1–2 prove behaviour on simplified infrastructure; subsequent sprints harden to full production stack.
7. **AWS-native, single-region multi-AZ** — all managed services (RDS, ElastiCache, EKS) deployed across at least 2 availability zones within a single AWS region; no cross-region requirement for v1.

---

## 3. High-Level Architecture (HLA)

```mermaid
flowchart LR
    C[Clients / Apps] --> G[Gateway API Layer]
    A[Admin UI] --> CFG[Config API]
    D[Analytics UI + Chat] --> AN[Analytics API]

    G --> SEL[NFR Parser + Model Selection Engine]
    SEL --> CACHE[Semantic Cache Service]
    SEL --> RL[Rate Limiter]
    RL --> |under limit| ROUTE[Failover Router]
    RL --> |over limit| RMQ[RabbitMQ Priority Queue]
    RMQ --> CONS[Queue Consumers]
    CONS --> ROUTE
    ROUTE --> PA[Provider Adapter Interface]

    PA --> P1[OpenAI]
    PA --> P2[Anthropic]
    PA --> P3[Google AI]
    PA --> P4[Azure OpenAI]

    G --> OBS[Telemetry + Audit Pipeline]
    CFG --> PG[(PostgreSQL — RDS)]
    AN --> PG
    CACHE --> VDB[(Qdrant — Vector Store)]
    CACHE --> RD[(Redis — ElastiCache)]
    RL --> RD
    SEL --> RD
    RMQ --> RD
    OBS --> CW[(CloudWatch Logs + Metrics)]
    OBS --> JG[(Jaeger / OTel Collector)]
    OBS --> GF[(Prometheus + Grafana)]
    CFG --> SM[AWS Secrets Manager]
```

### Component roles

| Layer | Component | Responsibilities |
|---|---|---|
| Gateway API | FastAPI service | Auth, validation, API contract enforcement, metadata assembly, rate limit check |
| Selection / Routing | NFR Parser + Model Selection Engine | NFR header parsing, weighted model scoring, failover chain execution |
| Cache | Semantic Cache Service | Redis exact-hash check → Qdrant cosine search → cache hit/miss decision |
| Queue / Throttle | Rate Limiter + RabbitMQ + Consumers | Token bucket enforcement, priority queue enqueue/dequeue, KEDA auto-scale |
| Provider Adapter | Provider Adapter Interface | Normalised `complete / embed / health / cost` per provider; error mapping |
| Control Plane | Config API + Admin UI | Models, routing rules, failover chains, thresholds, user tiers — all runtime-configurable |
| Analytics Plane | Analytics API + Dashboard + Chat | KPI aggregation, time-series charts, NL→SQL→LLM conversational interface |
| Data / State | PostgreSQL, Redis, Qdrant | System of record, hot state, semantic index |
| Observability | OTel, Prometheus, Grafana, CloudWatch | Distributed tracing, metrics, centralised structured logs, audit trail |
| Secrets | AWS Secrets Manager + External Secrets Operator | All credentials; no secrets in code, images, or committed env files |

---

## 4. Technology Stack

### 4.1 Production Target Stack (RFP-aligned)

| Domain | Selected | RFP Alignment | Decision |
|---|---|---|---|
| Backend API | FastAPI (Python 3.12) | API versioning, async, Pydantic validation | — |
| UI | React 18 + TypeScript + Recharts / Ant Design | Config UI + dashboard + chat | — |
| Relational DB | AWS RDS PostgreSQL 15 (Multi-AZ) | **Mandatory** (RFP §5.2) | — |
| Hot state / rate limit | AWS ElastiCache Redis 7 (Multi-AZ) | **Mandatory** (RFP §5.2) | — |
| Vector store | Qdrant (cosine similarity, 1536-dim) | Semantic caching (RFP §5.2) | — |
| **Queue** | **RabbitMQ** (K8s Operator, 3-node cluster) | Async queue contract (RFP §5.3) | **ADR-006** |
| Orchestration | AWS EKS (single region, multi-AZ) | **Mandatory** (RFP §5.2) | Q7 answer |
| Metrics | Prometheus + Grafana (kube-prometheus-stack) | **Mandatory** (RFP §5.2) | — |
| Tracing | OpenTelemetry SDK + OTel Collector + Jaeger | **Mandatory** (RFP §5.2) | — |
| Logging | Structured JSON → CloudWatch Logs | **Mandatory** (RFP §5.2) | — |
| **Secrets** | **AWS Secrets Manager** + External Secrets Operator | **Mandatory** (RFP §5.2) | Q8 answer |
| Auto-scaling | KEDA (queue depth trigger + CPU HPA) | RFP §4.4 AC-4.3 | — |
| Embedding model | OpenAI `text-embedding-ada-002` (or equivalent) | Semantic cache | — |

### 4.2 POC Stack (Sprints 1–2)

| Domain | POC choice | Production upgrade path |
|---|---|---|
| LLM integration | Intelligent LLM Gateway (custom component) | Direct provider adapters (OpenAI, Anthropic, Google, Azure) |
| Database | SQLite → PostgreSQL schema migrations committed from Sprint 1 | RDS PostgreSQL (cut-over at Sprint 3) |
| Cache / rate-limit state | In-memory Python dict + Redis-lite behaviour | ElastiCache Redis with AOF persistence |
| Queue | Asyncio sleep-and-retry | RabbitMQ cluster with KEDA (Sprint 2) |
| Secrets | Local `.env` (gitignored; not committed) | AWS SM + External Secrets Operator |
| Observability | SQLite analytics + basic logging | OTel + Prometheus + Grafana + CloudWatch |

### 4.3 Deployment Topology (Production)

```
AWS Region: {selected-region}
├── VPC
│   ├── Availability Zone A
│   │   ├── EKS Node Group (gateway pods, consumer pods)
│   │   ├── RDS PostgreSQL Primary
│   │   ├── ElastiCache Redis Primary
│   │   └── RabbitMQ Node 1
│   ├── Availability Zone B
│   │   ├── EKS Node Group (gateway pods, consumer pods)
│   │   ├── RDS PostgreSQL Standby (auto-failover)
│   │   ├── ElastiCache Redis Replica
│   │   └── RabbitMQ Node 2
│   └── Availability Zone C
│       ├── EKS Node Group (gateway pods, consumer pods)
│       ├── ElastiCache Redis Replica
│       └── RabbitMQ Node 3
├── AWS ALB (ingress; TLS 1.3; ACM certificate)
├── AWS Secrets Manager (VPC endpoint; no public internet path)
├── AWS ECR (container image registry)
├── Amazon CloudWatch (logs + metrics + alarms)
└── AWS KMS (encryption keys per data store)
```

**HA guarantees:**
- EKS: `PodAntiAffinity` rules spread gateway and consumer pods across all 3 AZs.
- RDS: Multi-AZ automatic failover (<60s RPO/RTO).
- ElastiCache: Multi-AZ with automatic replica promotion.
- RabbitMQ: 3-node quorum queue cluster; tolerates 1-node loss.
- No single point of failure in the data path for v1.

---

## 5. Contract and Specification Artefacts (Plan A)

V1.1 introduces four contract documents produced as Plan A deliverables. These replace the
high-level bullet descriptions in V1.0 §5 with implementation-grade specifications.

| Artefact | Document | Covers |
|---|---|---|
| **A1 — API Contract** | `docs/LLM_Gateway_API_Contract_V1.0.md` | All 18 endpoints; request/response schemas; async queue contract; error model; rate limit headers |
| **A2 — Data Contracts** | `docs/LLM_Gateway_Data_Contracts_V1.0.md` | DC-001 through DC-007; PostgreSQL schemas; Redis key patterns; Qdrant collection; retention matrix |
| **A3 — NFR Traceability Matrix** | `docs/LLM_Gateway_NFR_Traceability_Matrix_V1.0.md` | 131 RFP requirements → architecture control → metric target → validation evidence; 87% fully traced |
| **A4 — Security & Privacy Annex** | `docs/LLM_Gateway_Security_Annex_V1.0.md` | RBAC matrix; TLS 1.3 + mTLS; AES-256; AWS SM; API key lifecycle; input validation; audit log schema; CI/CD gates |
| **A5 — Queue Technology ADR** | `docs/adr/ADR-006-queue-technology-rabbitmq.md` | RabbitMQ selected; topology; message schema; KEDA scaling; DLX/DLQ contract |

### NFR and RFP requirement coverage (V1.1 view)

| RFP concern | Architectural control | Contract reference |
|---|---|---|
| Model auto-selection | NFR Parser → weighted scoring → Redis model registry | A1 §5; A2 DC-002; A3 §1 AC-1.x |
| Intelligent failover | Failover Router → Provider Adapter → circuit breaker (Redis) | A1 §5, §13; A2 DC-007; A3 §1 AC-2.x; ADR-001 |
| Semantic caching | Qdrant cosine search + Redis L1; configurable threshold | A1 §8; A2 DC-006; A3 §1 AC-3.x |
| Queue / 429 prevention | RabbitMQ priority queue; KEDA auto-scale; DLX | A1 §6; A2 DC-007; A3 §1 AC-4.x; ADR-006 |
| Tier throttling | Redis token bucket; tier cache; quota notification worker | A1 §14; A2 DC-003, DC-007; A3 §1 AC-5.x |
| Config UI | React frontend → Config API → PostgreSQL + Redis propagation | A1 §10–§12; A2 DC-004; A3 §1 AC-6.x |
| Analytics dashboard | Analytics API → DC-001 aggregations | A1 §9; A2 DC-001; A3 §1 AC-7.x |
| Conversational analytics | NL→SQL→LLM pipeline; session context | A1 §9; A3 §1 AC-8.x |
| Security | RBAC, TLS 1.3, mTLS, AES-256, AWS SM, SHA-256 key hash, SAST | A4 §1–§10; ADR-005 |
| Performance SLAs | Latency budget per hot-path component; HPA + KEDA | A3 §7; A4 §3 |
| Data governance | Retention matrix; deletion workflow; audit trail | A2 §9; A4 §8; A3 §11 |
| Governance / Day-2 | *(Phase C — deferred; see §8)* | — |

---

## 6. ADR Set

All architecture decisions are captured as accepted ADRs:

| ADR | Title | Status |
|---|---|---|
| ADR-001 | Layered, Stateless Architecture with Provider Abstraction | Accepted |
| ADR-002 | Data and State Architecture (PostgreSQL + Redis + Vector Store) | Accepted |
| ADR-003 | Asynchronous Queue Contract and Idempotency | Accepted |
| ADR-004 | POC-First Delivery Strategy for Sprints 1–2 | Accepted |
| ADR-005 | Observability and Security Baseline | Accepted |
| **ADR-006** | **Queue Technology — RabbitMQ** | **Accepted** |

---

## 7. Delivery Notes

- **Sprints 1–2** are POC-focused: validate routing, failover, cache, and queue behaviour on simplified infrastructure (SQLite, in-memory state, OpenRouter). Production migrations are tracked explicitly.
- **Sprint 3 onwards**: converge to production stack — RDS PostgreSQL, ElastiCache Redis, RabbitMQ cluster, Qdrant, EKS multi-AZ, AWS SM.
- **Phase B artefacts** (user stories, sequence diagrams, deployment view, config propagation spec) are the immediate next deliverables — see telemetry plan.
- **Phase C artefacts** (performance validation plan, SLO/SLI catalog, governance & Day-2 ops, data governance package, observability standards) are required before Phase 5 final review sign-off.

---

## 8. Open Items and Deferred Decisions

| # | Item | Deferred to | Owner |
|---|---|---|---|
| D-01 | Prompt redaction and privacy-by-default telemetry policy | Phase C — C4 (Data Governance Package) | Security Architect + Legal |
| D-02 | Controlled access to cached `response_payload` in Qdrant (role-based) | Phase C — C4 | Security Architect |
| D-03 | CloudWatch anomaly detection on DC-005 audit read volume | Phase C — C4 | DevOps Lead |
| D-04 | Legal hold operationalisation (process + tooling) | Phase C — C4 | Platform Lead + Legal |
| D-05 | Full RACI, change-control process, Day-2 on-call model | Phase C — C3 | Platform Lead |
| D-06 | Performance validation load profile and evidence package schema | Phase C — C1 | DevOps + QA Lead |
| D-07 | SLO/SLI catalog with error budget policy | Phase C — C2 | DevOps Lead |
| D-08 | Full OpenAPI 3.1 YAML specification | Phase 5 delivery | System Architect |
| D-09 | Provider onboarding / offboarding playbook | Phase C — C6 | Integration Architect |
| D-10 | Observability standards (OTel semantic conventions, metric taxonomy, log schema) | Phase C — C5 | DevOps Lead |
