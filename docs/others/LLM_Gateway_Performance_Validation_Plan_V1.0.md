# LLM Gateway — Performance Validation Plan

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §5.6, §11  
**Implements Plan C artifact:** C1  
**Trigger condition:** Production EKS stack deployed (Sprint 6+)

> This document defines the mandatory performance validation protocol for the LLM Gateway  
> Platform, aligned to RFP §11. All SLA targets reference `LLM_Gateway_NFR_Traceability_Matrix_V1.0.md` §7.  
> Evidence artefacts produced by this plan form part of the Phase 5 submission package.

---

## Table of Contents

1. [SLA Targets Under Validation](#1-sla-targets-under-validation)
2. [Load Profile Definition](#2-load-profile-definition)
3. [Payload Class Definitions](#3-payload-class-definitions)
4. [Test Scenarios](#4-test-scenarios)
5. [Measurement Rules](#5-measurement-rules)
6. [Test Script Organisation](#6-test-script-organisation)
7. [Test Environment Requirements](#7-test-environment-requirements)
8. [Evidence Package Schema](#8-evidence-package-schema)
9. [Pass / Fail Criteria](#9-pass--fail-criteria)
10. [Execution Checklist](#10-execution-checklist)

---

## 1. SLA Targets Under Validation

Each row is a binding SLA from RFP §5.6. The validation plan must produce evidence for every row.

| SLA ID | Metric | Target | Measurement scope |
|---|---|---|---|
| SLA-01 | Cached response latency P95 | < 500ms | Warm-cache requests only |
| SLA-02 | Uncached response latency P95 | < 2,000ms | Cache-miss requests only |
| SLA-03 | Gateway processing overhead P95 | < 100ms | Isolated gateway span (excl. LLM call) |
| SLA-04 | Sustained throughput | > 10,000 RPS | Plateau phase, all tiers combined |
| SLA-05 | Cache lookup latency P95 | < 50ms | `cache_lookup` OTel span |
| SLA-06 | Failover execution time | < 500ms | From primary failure to successful response |
| SLA-07 | Queue processing wait P95 | < 200ms | From enqueue to consumer pick-up |
| SLA-08 | System availability | > 99.95% | Over 72-hour sustained run |
| SLA-09 | Error rate | < 0.1% | All requests; excl. intentional impairment |
| SLA-10 | Auto-scale response time | < 2 minutes | Trigger metric breach → new pod Ready |
| SLA-11 | Config propagation | < 30 seconds | PUT /v1/routing → all instances using new config |

---

## 2. Load Profile Definition

### 2.1 Traffic composition (RFP §11 warm/cold cache mix)

| Traffic class | Share | Description |
|---|---|---|
| Warm-cache requests | 60% | Prompts drawn from the warm prompt corpus; expect cache hit rate ≥ 95% within this class |
| Cold-cache requests | 40% | Novel prompts not in cache; all forwarded to LLM provider |

### 2.2 Tier traffic mix

| Tier | Share | Per-minute RPS at 10K RPS plateau |
|---|---|---|
| Enterprise | 10% | 1,000 RPS |
| Pro | 35% | 3,500 RPS |
| Basic | 40% | 4,000 RPS |
| Free | 15% | 1,500 RPS |

### 2.3 Request mode mix

| Mode | Share | Description |
|---|---|---|
| Synchronous (200 OK path) | 80% | Requests within per-tier rate limit |
| Queued (202 path) | 20% | Requests deliberately exceeding per-tier limit to exercise queue |

### 2.4 Ramp profile

```
Phase 1 — Warm-up:        0–5 minutes    Ramp from 0 to 1,000 RPS linearly
Phase 2 — Ramp-up:        5–15 minutes   Ramp from 1,000 to 10,000 RPS linearly
Phase 3 — Steady state:   15–45 minutes  Hold at 10,000 RPS (30-minute minimum per RFP §11.3)
Phase 4 — Impairment:     45–55 minutes  Inject failure scenarios (see §4)
Phase 5 — Recovery:       55–65 minutes  Remove impairments; measure recovery
Phase 6 — Cool-down:      65–70 minutes  Ramp down to 0
```

Total test run duration: **70 minutes minimum** per execution.

---

## 3. Payload Class Definitions

Three payload classes × two modes = 6 payload variants. Each is a fixed, reproducible prompt + expected structure.

| Class | Prompt tokens | Completion tokens | Description | File |
|---|---|---|---|---|
| Short-sync | 50–150 | 50–200 | Single-turn factual query | `payloads/short_sync.json` |
| Medium-sync | 400–800 | 200–500 | Multi-turn conversation (3 prior turns) | `payloads/medium_sync.json` |
| Long-sync | 2,000–4,000 | 500–1,000 | Document summarisation | `payloads/long_sync.json` |
| Short-async | 50–150 | 50–200 | Short-sync variant submitted over rate limit | `payloads/short_async.json` |
| Medium-async | 400–800 | 200–500 | Medium-sync variant submitted over rate limit | `payloads/medium_async.json` |
| Long-async | 2,000–4,000 | 500–1,000 | Long-sync variant submitted over rate limit | `payloads/long_async.json` |

Payload corpus files are committed to:
```
apps/server/test/performance/payloads/
```
per the monorepo structure in `docs/MonoRepoArchitecture.md`.

---

## 4. Test Scenarios

### Scenario A — Baseline Steady-State (SLA-01 through SLA-05, SLA-08, SLA-09)

**Purpose:** Validate all latency, throughput, availability, and error rate targets under normal operating conditions.

```
- No fault injection
- Full 2.1 traffic composition + 2.2 tier mix + 2.3 mode mix
- 30-minute steady-state phase at 10,000 RPS
- Measure: P50, P95, P99 latency per request class; RPS plateau; error rate; cache hit rate
```

### Scenario B — Failover Chain Traversal (SLA-06)

**Purpose:** Validate failover execution time < 500ms through all 4 levels.

```
For each failover level (L1 through L4):
  1. Trigger POST /v1/admin/simulate-failure on the primary provider (timeout mode)
  2. Send 100 requests
  3. Measure: elapsed time from request receipt to successful response
  4. Assert: P95 failover time < 500ms
  5. Cancel simulation; allow circuit breaker to recover
  6. Repeat for next level
```

### Scenario C — Queue Priority and Wait Time (SLA-07)

**Purpose:** Validate queue P95 wait time < 200ms and priority ordering under 2× tier rate limit burst.

```
- Ramp all tiers to 2× their per-minute limit simultaneously
- Run for 10 minutes
- Measure: queue_wait OTel span P95 per tier
- Assert: Enterprise requests consistently processed before Free under concurrent load
- Assert: No 429 responses (all overflow requests receive 202)
- Assert: Queue depth drains within 60s after burst ends (KEDA scale-out confirmed)
```

### Scenario D — Provider Impairment (SLA-08, SLA-09)

**Purpose:** Validate availability and error rate targets survive a provider brownout.

```
1. Simulate 50% failure rate on primary provider (error_5xx mode) for 10 minutes
2. Maintain 10,000 RPS during impairment
3. Measure: availability (200+202 responses / total), error rate (502+504 / total)
4. Assert: availability > 99.95%, error rate < 0.1%
5. Cancel simulation; measure recovery time
```

### Scenario E — Auto-Scale Response (SLA-10)

**Purpose:** Validate KEDA and HPA scale-out within 2 minutes of threshold breach.

```
1. Start at 1,000 RPS (2 gateway replicas, 2 consumer replicas — baseline)
2. Ramp to 10,000 RPS in 60 seconds (triggering HPA CPU threshold)
3. Simultaneously push queue depth above KEDA threshold (100 messages)
4. Measure: time from metric threshold breach to new pod Ready
5. Assert: new gateway pod Ready within 2 minutes
6. Assert: new consumer pod Ready within 60 seconds (per AC-4.3)
```

### Scenario F — Config Propagation Under Load (SLA-11)

**Purpose:** Validate < 30s propagation while gateway is under full production load.

```
1. Maintain 5,000 RPS steady-state
2. Send PUT /v1/routing with a threshold change (0.95 → 0.90)
3. Record timestamp T0 = API response time
4. Monitor subsequent requests; record T1 = first request that uses new threshold
5. Assert: T1 - T0 < 30 seconds
6. Repeat 5 times; assert all iterations pass
```

---

## 5. Measurement Rules

### 5.1 Latency measurement

- **Clock:** OTel span timestamps (server-side, wall clock UTC). Client-side timing is supplementary only.
- **Scope:** `total_request` span = from first byte received to last byte sent. Gateway overhead span = `total_request` minus `llm_call` child span.
- **Percentile method:** HDR Histogram (high dynamic range) over the full steady-state phase (30 minutes minimum). Not rolling window.
- **Warm-up exclusion:** First 5 minutes of ramp-up excluded from percentile calculations.
- **Reporting:** P50, P95, P99 reported per scenario, per payload class, per tier.

### 5.2 Throughput measurement

- **Definition:** Successful responses (HTTP 200 + HTTP 202) per second, measured at the gateway ingress (ALB access logs).
- **Plateau confirmation:** RPS must be stable within ±5% for at least 10 consecutive minutes to count as a sustained plateau.

### 5.3 Availability measurement

- **Formula:** `(total_requests - error_responses) / total_requests × 100`
- **Error responses:** HTTP 500, 502, 503, 504 only. HTTP 429 and 202 are NOT errors.
- **Window:** Full 72-hour run for availability SLA; impairment scenario window for scenario-specific measurement.

### 5.4 Queue wait timing

- **Definition:** OTel span `queue_wait` = timestamp of RabbitMQ `basic.deliver` minus `enqueued_at` timestamp stored in message header.
- **Reporting:** P95 per tier across steady-state phase.

### 5.5 Failover timing

- **Definition:** Time from primary provider timeout (450ms) to final response returned to client.
- **Source:** OTel span `failover_total` = sum of all failover level attempt spans.
- **Reporting:** P95 across all failover scenario requests.

### 5.6 Reproducibility requirement

All load test scripts must:
- Be committed to `apps/server/test/performance/` in the monorepo.
- Be executable with a single command: `make perf-test SCENARIO=A ENV=prod`.
- Produce identical results (within ±2% of P95) on two consecutive runs against the same environment.
- Include a `perf-test-config.yaml` specifying all parameters (RPS, duration, payload paths, tier distribution).

---

## 6. Test Script Organisation

```
apps/server/test/performance/
├── perf-test-config.yaml          # master config (RPS, duration, tier mix, payload paths)
├── Makefile                       # make targets per scenario
├── payloads/
│   ├── short_sync.json
│   ├── medium_sync.json
│   ├── long_sync.json
│   ├── short_async.json
│   ├── medium_async.json
│   └── long_async.json
├── scenarios/
│   ├── scenario_a_baseline.js     # k6 script
│   ├── scenario_b_failover.js
│   ├── scenario_c_queue.js
│   ├── scenario_d_impairment.js
│   ├── scenario_e_autoscale.js
│   └── scenario_f_propagation.js
├── lib/
│   ├── auth.js                    # API key injection helpers
│   ├── metrics.js                 # custom k6 metrics (queue_wait, failover_time)
│   └── assertions.js              # shared SLA assertion functions
└── reports/
    └── .gitkeep                   # output directory (gitignored; CI uploads to S3)
```

**Tool:** k6 (Grafana k6) — chosen for native Prometheus remote-write output, OTel trace injection, and Kubernetes-native execution via k6 Operator.

---

## 7. Test Environment Requirements

| Requirement | Specification |
|---|---|
| Gateway replicas | 3 (baseline); HPA enabled (max 20) |
| Consumer replicas | 2 (baseline); KEDA enabled (max 30) |
| RabbitMQ | 3-node quorum cluster |
| RDS PostgreSQL | Multi-AZ; production-equivalent instance size |
| ElastiCache Redis | Multi-AZ; production-equivalent instance size |
| Qdrant | Pre-seeded with 50,000 cached entries (warm corpus) |
| LLM providers | At least 3 providers active with real API keys |
| Network | Same VPC as production; no artificial throttling |
| Observation tools | Prometheus + Grafana + OTel Collector + CloudWatch all running |
| Data isolation | Dedicated test namespace or test-specific API keys; results do not pollute production analytics |

---

## 8. Evidence Package Schema

The Phase 5 submission must include the following artefacts, all committed to `docs/performance-evidence/`:

| Artefact | File name | Contents |
|---|---|---|
| Test run summary | `run-{date}-summary.md` | Scenario, environment, start/end time, k6 version, pass/fail verdict per SLA |
| Raw P95/P99 tables | `run-{date}-latency.csv` | Per-scenario, per-payload-class, per-tier latency percentiles |
| Throughput chart | `run-{date}-throughput.png` | RPS over time (ramp + plateau + impairment + recovery) |
| Error rate chart | `run-{date}-error-rate.png` | Error rate over time; impairment window highlighted |
| Queue depth chart | `run-{date}-queue-depth.png` | Per-tier RabbitMQ queue depth over time |
| Failover timing table | `run-{date}-failover.csv` | Per-level failover P95 timing |
| Auto-scale event log | `run-{date}-autoscale.csv` | Metric threshold breach timestamp → pod Ready timestamp per scale event |
| Config propagation log | `run-{date}-propagation.csv` | T0 (PUT response) → T1 (new config active) per iteration |
| SAST scan report | `sast-{date}-report.html` | Latest CI security gate output (zero Critical/High required) |
| Container image scan | `image-scan-{date}.json` | AWS ECR Trivy scan for all produced images |
| k6 script commit hash | `run-{date}-summary.md` | Git SHA of the performance test scripts used |

---

## 9. Pass / Fail Criteria

A scenario **passes** when all of the following are true:

1. Every SLA target in §1 is met at the stated percentile across the full steady-state phase.
2. Reproducibility confirmed: two consecutive runs produce P95 values within ±2%.
3. No unhandled exceptions or panic-level errors in gateway, consumer, or worker logs during steady state.
4. All evidence artefacts in §8 are present and complete.
5. SAST scan report shows zero Critical or High CVEs.

A scenario **fails** if any one condition is not met. Failures must be filed as bugs with severity Sev-1 (SLA breach) or Sev-2 (evidence gap) and resolved before Phase 5 submission.

---

## 10. Execution Checklist

```
Pre-run:
  [ ] Production-equivalent environment confirmed (§7)
  [ ] Qdrant seeded with 50,000 warm corpus entries
  [ ] All 3+ LLM providers healthy (GET /v1/health → all providers: healthy)
  [ ] Prometheus scraping all services (verify in Grafana)
  [ ] OTel Collector forwarding traces
  [ ] k6 Operator installed in test namespace
  [ ] perf-test-config.yaml parameters reviewed and approved

During run:
  [ ] Grafana dashboard open on second screen (golden signals visible)
  [ ] CloudWatch alarms muted for test-specific API keys (prevent false pages)
  [ ] Scenario impairment steps executed at correct timestamps

Post-run:
  [ ] k6 summary output saved to reports/ and uploaded to S3
  [ ] Grafana panels exported as PNG for evidence package
  [ ] OTel traces spot-checked for correct span structure
  [ ] All evidence artefacts committed to docs/performance-evidence/
  [ ] Pass/fail verdict recorded in run-{date}-summary.md
  [ ] Failures filed as bugs in issue tracker with SLA ID reference
```
