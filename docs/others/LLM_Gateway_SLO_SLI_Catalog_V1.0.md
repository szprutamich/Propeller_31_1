# LLM Gateway — SLO / SLI Catalog

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §5.6  
**Implements Plan C artifact:** C2  
**Trigger condition:** Prometheus + Grafana deployed (Sprint 5+)

> Each SLO row maps one RFP §5.6 metric to: SLI definition, data source, owner,  
> Grafana panel, AlertManager rule, and error budget policy.  
> All metric names follow the observability standards in `LLM_Gateway_Observability_Standards_V1.0.md` (C5).

---

## Table of Contents

1. [SLO Inventory](#1-slo-inventory)
2. [Error Budget Policy](#2-error-budget-policy)
3. [SLO Dashboard Specification](#3-slo-dashboard-specification)
4. [Alert Rules](#4-alert-rules)
5. [SLO Review Cadence](#5-slo-review-cadence)

---

## 1. SLO Inventory

### SLO-01 — Cached Response Latency

| Field | Value |
|---|---|
| **SLO target** | 99% of cached requests respond in < 500ms |
| **SLI definition** | `rate(gateway_request_duration_seconds_bucket{cache_hit="true",le="0.5"}[5m]) / rate(gateway_request_duration_seconds_count{cache_hit="true"}[5m])` |
| **Data source** | Prometheus — `gateway` service `/metrics` |
| **OTel span** | `total_request` where `cache_hit=true` |
| **Dashboard panel** | "Cached P95 Latency" — line chart, 5m rolling window |
| **Owner** | Platform Engineer |
| **RFP reference** | §5.6 SLA-01 |
| **Error budget** | 1% of cached requests may exceed 500ms per 30-day window (≈ 43.2 min of budget) |

---

### SLO-02 — Uncached Response Latency

| Field | Value |
|---|---|
| **SLO target** | 95% of uncached requests respond in < 2,000ms |
| **SLI definition** | `rate(gateway_request_duration_seconds_bucket{cache_hit="false",le="2.0"}[5m]) / rate(gateway_request_duration_seconds_count{cache_hit="false"}[5m])` |
| **Data source** | Prometheus — `gateway` service |
| **OTel span** | `total_request` where `cache_hit=false` |
| **Dashboard panel** | "Uncached P95 Latency" — line chart |
| **Owner** | Platform Engineer |
| **RFP reference** | §5.6 SLA-02 |
| **Error budget** | 5% of uncached requests may exceed 2,000ms per 30-day window |

---

### SLO-03 — Gateway Overhead

| Field | Value |
|---|---|
| **SLO target** | 99% of requests have gateway overhead < 100ms |
| **SLI definition** | `rate(gateway_overhead_duration_seconds_bucket{le="0.1"}[5m]) / rate(gateway_overhead_duration_seconds_count[5m])` |
| **Data source** | Prometheus — `gateway_overhead_ms` stored in DC-001 per-request record; exposed via custom histogram |
| **OTel span** | `gateway_overhead` = `total_request` minus `llm_call` child span |
| **Dashboard panel** | "Gateway Overhead P95" — line chart |
| **Owner** | Backend Lead |
| **RFP reference** | §5.6 SLA-03 |
| **Error budget** | 1% of requests may exceed 100ms overhead per 30-day window |

---

### SLO-04 — Throughput

| Field | Value |
|---|---|
| **SLO target** | Sustained throughput > 10,000 RPS during peak windows |
| **SLI definition** | `sum(rate(gateway_requests_total{status=~"2.."}[1m]))` > 10000 during declared peak windows |
| **Data source** | Prometheus — `gateway_requests_total` counter |
| **Dashboard panel** | "Requests Per Second" — line chart with 10K RPS threshold line |
| **Owner** | Platform Engineer |
| **RFP reference** | §5.6 SLA-04 |
| **Error budget** | Throughput below 10K RPS for > 0.05% of peak-window time triggers review |

---

### SLO-05 — Cache Lookup Latency

| Field | Value |
|---|---|
| **SLO target** | 95% of cache lookups complete in < 50ms |
| **SLI definition** | `rate(gateway_cache_lookup_duration_seconds_bucket{le="0.05"}[5m]) / rate(gateway_cache_lookup_duration_seconds_count[5m])` |
| **Data source** | Prometheus — `cache_lookup` OTel span exported as histogram |
| **OTel span** | `cache_lookup` |
| **Dashboard panel** | "Cache Lookup P95" — line chart |
| **Owner** | Platform Engineer |
| **RFP reference** | §5.6 SLA-05 |
| **Error budget** | 5% of lookups may exceed 50ms per 30-day window |

---

### SLO-06 — Failover Execution Time

| Field | Value |
|---|---|
| **SLO target** | 99% of failover events complete in < 500ms |
| **SLI definition** | `rate(gateway_failover_duration_seconds_bucket{le="0.5"}[5m]) / rate(gateway_failover_duration_seconds_count[5m])` |
| **Data source** | Prometheus — `failover_total` OTel span |
| **OTel span** | `failover_total` |
| **Dashboard panel** | "Failover P95 Duration" — line chart |
| **Owner** | Platform Engineer |
| **RFP reference** | §5.6 SLA-06 |
| **Error budget** | 1% of failover events may exceed 500ms per 30-day window |

---

### SLO-07 — Queue Wait Time

| Field | Value |
|---|---|
| **SLO target** | 95% of queued requests wait < 200ms before consumer pick-up |
| **SLI definition** | `rate(gateway_queue_wait_seconds_bucket{le="0.2"}[5m]) / rate(gateway_queue_wait_seconds_count[5m])` |
| **Data source** | Prometheus — `queue_wait` OTel span; also derivable from RabbitMQ `basic.deliver` timestamp minus `enqueued_at` message header |
| **OTel span** | `queue_wait` |
| **Dashboard panel** | "Queue Wait P95 by Tier" — multi-line chart (one line per tier) |
| **Owner** | Platform Engineer |
| **RFP reference** | §5.6 SLA-07 |
| **Error budget** | 5% of queued requests may exceed 200ms per 30-day window |

---

### SLO-08 — System Availability

| Field | Value |
|---|---|
| **SLO target** | > 99.95% of requests receive a non-5xx response |
| **SLI definition** | `1 - (rate(gateway_requests_total{status=~"5.."}[5m]) / rate(gateway_requests_total[5m]))` |
| **Data source** | Prometheus — `gateway_requests_total` labelled by HTTP status |
| **Dashboard panel** | "Availability %" — single stat + time series |
| **Owner** | Platform Lead |
| **RFP reference** | §5.6 SLA-08 |
| **Error budget** | 0.05% error allowance = 21.6 minutes per 30-day window |

---

### SLO-09 — Error Rate

| Field | Value |
|---|---|
| **SLO target** | Error rate < 0.1% of all requests |
| **SLI definition** | `rate(gateway_requests_total{status=~"5.."}[5m]) / rate(gateway_requests_total[5m]) * 100` < 0.1 |
| **Data source** | Prometheus — `gateway_requests_total` |
| **Dashboard panel** | "Error Rate %" — line chart with 0.1% threshold line |
| **Owner** | Platform Engineer |
| **RFP reference** | §5.6 SLA-09 |
| **Error budget** | Linked to SLO-08; any breach triggers Sev-1 incident |

---

### SLO-10 — Auto-Scale Response Time

| Field | Value |
|---|---|
| **SLO target** | New pod Ready within 2 minutes of KEDA/HPA trigger |
| **SLI definition** | `kube_pod_status_ready_time - keda_scaledobject_trigger_time` < 120 seconds |
| **Data source** | Prometheus — `kube_pod_status_ready` (kube-state-metrics) + KEDA ScaledObject metrics |
| **Dashboard panel** | "Scale-Out Response Time" — scatter plot per event |
| **Owner** | DevOps Lead |
| **RFP reference** | §5.6 SLA-10 |
| **Error budget** | 3 scale-out events per 30-day window may exceed 2 minutes before review |

---

### SLO-11 — Config Propagation

| Field | Value |
|---|---|
| **SLO target** | 100% of config changes propagate to all instances within 30 seconds |
| **SLI definition** | `propagation_lag_seconds{change_type=~".+"}` < 30 (Gauge from propagation worker) |
| **Data source** | Prometheus — `propagation_lag_seconds` emitted by propagation worker (see B4 §7.1) |
| **Dashboard panel** | "Config Propagation Lag" — gauge + time series |
| **Owner** | Platform Engineer |
| **RFP reference** | §5.6 SLA-11; B4 §7 |
| **Error budget** | Zero tolerance — any propagation exceeding 30s is a Sev-1 incident |

---

## 2. Error Budget Policy

### 2.1 Budget burn rate alerts

Two alert thresholds per SLO using multi-window, multi-burn-rate alerting (Google SRE model):

| Burn rate | Lookback window | Severity | Action |
|---|---|---|---|
| > 14× | 1 hour | **Sev-1** | Page on-call immediately; incident bridge opened |
| > 6× | 6 hours | **Sev-2** | Notify on-call; investigate within 30 minutes |
| > 3× | 24 hours | **Sev-3** | Notify team channel; investigate within 4 hours |
| > 1× | 72 hours | **Advisory** | Weekly SLO review agenda item |

### 2.2 Budget exhaustion consequences

| Budget consumed | Action |
|---|---|
| < 50% | Normal operations |
| 50–75% | Engineering review; root cause analysis for top error contributors |
| 75–100% | Feature freeze on non-critical work; all capacity focused on reliability |
| 100% | Incident declared; post-mortem mandatory; Phase 5 submission blocked until resolved |

### 2.3 Budget reset

Error budgets reset on the 1st of each calendar month at 00:00 UTC. Historical budget consumption is retained in Grafana for trend analysis.

---

## 3. SLO Dashboard Specification

All SLO panels are in the Grafana dashboard: **`LLM Gateway — SLO Overview`** (JSON committed to `apps/server/monitoring/dashboards/slo-overview.json`).

### Required panels

| Panel | Type | Rows | Query |
|---|---|---|---|
| Availability 30d | Stat (green/red) | SLO-08 | Rolling 30-day availability % |
| Error Rate | Time series | SLO-09 | 5-minute rate, 0.1% threshold line |
| Cached Latency P95 | Time series | SLO-01 | 5m rolling P95, 500ms threshold line |
| Uncached Latency P95 | Time series | SLO-02 | 5m rolling P95, 2000ms threshold line |
| Gateway Overhead P95 | Time series | SLO-03 | 5m rolling P95, 100ms threshold line |
| Cache Lookup P95 | Time series | SLO-05 | 5m rolling P95, 50ms threshold line |
| Failover P95 | Time series | SLO-06 | 5m rolling P95, 500ms threshold line |
| Queue Wait P95 by Tier | Multi-line | SLO-07 | Per-tier 5m rolling P95, 200ms threshold line |
| RPS | Time series | SLO-04 | 1m rate, 10K RPS threshold line |
| Error Budget Burn Rate | Gauge | All | Multi-window burn rate (1h, 6h, 24h, 72h) |
| Config Propagation Lag | Gauge + time series | SLO-11 | `propagation_lag_seconds` gauge |
| Auto-Scale Events | Table | SLO-10 | Scale event timestamps + duration |

---

## 4. Alert Rules

All alert rules are defined in `apps/server/monitoring/alerts/slo-alerts.yaml` (Prometheus AlertManager format).

### SLO-01 — Cached Latency Burn (example rule)

```yaml
groups:
  - name: slo_cached_latency
    rules:
      - alert: CachedLatencyBurnRateHigh
        expr: |
          (
            rate(gateway_request_duration_seconds_bucket{cache_hit="true",le="0.5"}[1h])
            / rate(gateway_request_duration_seconds_count{cache_hit="true"}[1h])
          ) < (1 - 14 * 0.01)
        for: 2m
        labels:
          severity: sev1
          slo: slo-01
        annotations:
          summary: "SLO-01 cached latency budget burning at 14x rate (1h window)"
          runbook: "https://wiki/runbooks/slo-01-cached-latency"

      - alert: CachedLatencyBurnRateMedium
        expr: |
          (
            rate(gateway_request_duration_seconds_bucket{cache_hit="true",le="0.5"}[6h])
            / rate(gateway_request_duration_seconds_count{cache_hit="true"}[6h])
          ) < (1 - 6 * 0.01)
        for: 15m
        labels:
          severity: sev2
          slo: slo-01
        annotations:
          summary: "SLO-01 cached latency budget burning at 6x rate (6h window)"
          runbook: "https://wiki/runbooks/slo-01-cached-latency"
```

The same pattern (14× / 6× / 3× burn rates, 1h / 6h / 24h windows) applies to SLO-02 through SLO-11. Individual rule files committed to `apps/server/monitoring/alerts/`.

### Zero-tolerance alert (SLO-11)

```yaml
      - alert: ConfigPropagationSLABreach
        expr: propagation_lag_seconds > 30
        for: 0m
        labels:
          severity: sev1
          slo: slo-11
        annotations:
          summary: "Config propagation exceeded 30s SLA — immediate investigation required"
          runbook: "https://wiki/runbooks/slo-11-config-propagation"
```

---

## 5. SLO Review Cadence

| Cadence | Activity | Owner |
|---|---|---|
| Weekly | Review error budget burn rate for all SLOs; triage Sev-3 / advisory alerts | Platform Lead + on-call engineer |
| Monthly | Full SLO report: budget consumption, trend, top error contributors, improvement actions | Platform Lead |
| Quarterly | SLO target review: are targets still appropriate? Adjust based on user feedback and system maturity | Platform Lead + Product Owner |
| Phase 5 gate | All 11 SLOs must show green (≥ 99% of budget remaining) over the 72-hour performance validation run | Platform Lead + QA Lead |
