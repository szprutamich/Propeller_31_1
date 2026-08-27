# LLM Gateway — Cost Management Annex

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §4.3, §4.7, §5.6  
**Implements Plan D artifact:** D4  

> This annex extends the cost tracking defined in A1/A2/A3 with proactive cost management:  
> per-tier budget guardrails, a FinOps model, cost anomaly alerting, and provider cost  
> optimisation triggers. It closes evaluation gap G-04 identified in `full-evaluation-2026-08-27.md`.

---

## Table of Contents

1. [Cost Data Model](#1-cost-data-model)
2. [Per-Tier Daily Budget Guardrails](#2-per-tier-daily-budget-guardrails)
3. [FinOps Model](#3-finops-model)
4. [Cost Anomaly Detection](#4-cost-anomaly-detection)
5. [Provider Cost Optimisation Triggers](#5-provider-cost-optimisation-triggers)
6. [Cost Dashboard Panels](#6-cost-dashboard-panels)

---

## 1. Cost Data Model

Cost data flows from the provider adapter through to analytics via DC-001 and the Prometheus metric `gateway_cost_usd_total`.

### 1.1 Per-request cost calculation

```
cost_usd = (prompt_tokens / 1000 × cost_per_1k_input_tokens_usd)
         + (completion_tokens / 1000 × cost_per_1k_output_tokens_usd)

cost_usd = 0.00 when cache_hit = true (no LLM call made)
```

Both `cost_per_1k_input_tokens_usd` and `cost_per_1k_output_tokens_usd` are read from the DC-002 model registry at request time (Redis read-through, <10ms).

### 1.2 Cost savings calculation

```
baseline_cost_usd   = avg cost of the most expensive active model × total requests
actual_cost_usd     = SUM(cost_usd) FROM requests WHERE requested_at >= window
cache_savings_usd   = SUM(cost_usd of original LLM call) × hit_count FROM dc_006
routing_savings_usd = baseline_cost_usd - actual_cost_usd - cache_savings_usd
total_savings_usd   = cache_savings_usd + routing_savings_usd
savings_percent     = total_savings_usd / baseline_cost_usd × 100
```

These figures are returned by `GET /v1/analytics/metrics` and displayed in the cost savings panel.

---

## 2. Per-Tier Daily Budget Guardrails

### 2.1 Budget definitions

| Tier | Default daily token budget | Default daily cost cap (USD) | Behaviour on cap |
|---|---|---|---|
| Free | 50,000 tokens | $0.10 | Hard stop — 429 quota_exceeded |
| Basic | 500,000 tokens | $1.00 | Hard stop — 429 quota_exceeded |
| Pro | 5,000,000 tokens | $10.00 | Soft warning at 80%; hard stop at 100% |
| Enterprise | Configurable per contract | Configurable | Notification only (no hard stop) |

Budgets are configurable per user via `PUT /v1/users/{user_id}/quota` (Phase C delivery; see §2.3).

### 2.2 Enforcement mechanism

Token budget enforcement uses the same Redis counter pattern as request quota:

```
Redis key:  token_budget:{user_id}:daily       (atomic INCRBY on each request)
TTL:        seconds until midnight UTC
Check:      before routing, after model selection (token count estimated from prompt length)
            actual token count written back to DC-001 after LLM response received
```

Because exact token counts are only known after the LLM responds, enforcement uses a two-phase approach:

1. **Pre-request:** Estimate prompt tokens from character count (÷ 4). Reject if estimated tokens would exceed remaining budget.
2. **Post-request:** Write actual token count to Redis. If actual exceeds the remaining budget (estimation error), flag the overage for the next request's pre-check.

Over-estimation is preferred to under-estimation: better to reject a borderline request than to silently exceed the budget.

### 2.3 Budget management API

```
GET  /v1/users/{user_id}/quota          # current quota and budget status (Phase C)
PUT  /v1/users/{user_id}/quota          # update daily token budget and cost cap (admin)
```

Until the quota management endpoint is formally added to A1, budget adjustments are performed via direct DC-003 updates by Platform Engineers.

---

## 3. FinOps Model

### 3.1 Cost attribution

All costs are attributed at three levels for FinOps reporting:

| Level | Attribute | Source |
|---|---|---|
| Per-request | `cost_usd` in DC-001 | Provider adapter at response time |
| Per-user/tier | `SUM(cost_usd) GROUP BY user_id, tier_at_request` | DC-001 aggregation |
| Per-model/provider | `SUM(cost_usd) GROUP BY model_used, provider_used` | DC-001 aggregation |

### 3.2 Monthly cost forecast

The monthly cost forecast is computed on the 1st of each month from the prior month's actuals:

```sql
SELECT
  model_used,
  provider_used,
  tier_at_request,
  SUM(cost_usd)                                      AS last_month_cost_usd,
  SUM(cost_usd) * 1.10                               AS forecast_next_month_usd,  -- 10% growth assumption
  AVG(cost_usd)                                      AS avg_cost_per_request,
  COUNT(*)                                           AS request_count,
  SUM(CASE WHEN cache_hit THEN 1 ELSE 0 END) * 1.0
    / COUNT(*)                                       AS cache_hit_rate
FROM requests
WHERE requested_at >= date_trunc('month', now() - INTERVAL '1 month')
  AND requested_at <  date_trunc('month', now())
  AND status = 'success'
GROUP BY model_used, provider_used, tier_at_request
ORDER BY last_month_cost_usd DESC;
```

The forecast report is committed to `docs/governance/cost-reports/YYYY-MM.md` by the Platform Lead on the first working day of each month.

### 3.3 Cost reduction levers

| Lever | Expected saving | Implementation |
|---|---|---|
| Increase cache hit rate (lower threshold) | 5–15% | `PUT /v1/routing` with lower `similarity_threshold` |
| Route more traffic to cheaper models for low-accuracy NFR | 10–30% | Update NFR mapping in `PUT /v1/routing` |
| Promote lower-cost providers for standard NFR workloads | 5–20% | Update model NFR scores via `PUT /v1/models/{id}` |
| Reduce `max_tokens` default | 3–10% | Config change in model defaults |
| Increase Free/Basic tier caching aggressiveness | 2–8% | Tier-specific similarity threshold (future enhancement) |

---

## 4. Cost Anomaly Detection

### 4.1 CloudWatch anomaly detection alarms

The following CloudWatch Metric Math alarms operate on the `gateway_cost_usd_total` Prometheus metric exported to CloudWatch via the CloudWatch metrics exporter:

| Alarm | Expression | Threshold | Severity |
|---|---|---|---|
| `CostSpikeHourly` | `SUM(gateway_cost_usd_total[1h])` | > 3× 7-day same-hour baseline | Sev-2 |
| `CostSpikeDaily` | `SUM(gateway_cost_usd_total[24h])` | > 2× 7-day rolling avg | Sev-2 |
| `CostPerRequestSpike` | `AVG(gateway_cost_usd_total / gateway_requests_total[5m])` | > 5× 30-day avg | Sev-2 |
| `UnexpectedFreeProviderCost` | Provider cost when `cache_hit=true` rate | > 0 (cache hits should cost $0) | Sev-1 |

### 4.2 AlertManager cost alert rule

```yaml
groups:
  - name: cost_anomaly
    rules:
      - alert: CostPerRequestSpike
        expr: |
          (
            rate(gateway_cost_usd_total[5m])
            / rate(gateway_requests_total{status="200"}[5m])
          ) > (
            avg_over_time(
              (rate(gateway_cost_usd_total[5m]) / rate(gateway_requests_total{status="200"}[5m]))[30d:5m]
            ) * 5
          )
        for: 10m
        labels:
          severity: sev2
          category: cost
        annotations:
          summary: "Cost per request is 5x above 30-day average"
          runbook: "https://wiki/runbooks/cost-anomaly"

      - alert: CostBudgetExhausted
        expr: |
          gateway_cost_usd_total{tier="free"} > 0.10
          or gateway_cost_usd_total{tier="basic"} > 1.00
        for: 0m
        labels:
          severity: sev2
          category: cost
        annotations:
          summary: "Daily cost cap exceeded for tier {{ $labels.tier }}"
          runbook: "https://wiki/runbooks/cost-budget"
```

### 4.3 Cost anomaly investigation runbook

```
Trigger: CostSpikeHourly or CostPerRequestSpike alert fires

Steps:
1. Query: SELECT model_used, provider_used, COUNT(*), SUM(cost_usd)
          FROM requests WHERE requested_at >= now()-'1h'
          GROUP BY model_used, provider_used ORDER BY SUM(cost_usd) DESC
   → Identify which model/provider is driving the spike

2. Check cache hit rate in the same window:
   SELECT AVG(cache_hit::int) FROM requests WHERE requested_at >= now()-'1h'
   → If cache_hit rate dropped sharply: cache is cold or Qdrant is down

3. Check if an expensive model was recently enabled or promoted in routing:
   SELECT * FROM audit_log WHERE event_type='config_change' AND timestamp >= now()-'2h'

4. If a misconfiguration is found: rollback via POST /v1/routing/rollback
5. If Qdrant is down: check GET /v1/health → restart Qdrant pod if needed
6. File a cost incident report if spend > 2× daily budget within a single hour
```

---

## 5. Provider Cost Optimisation Triggers

The following conditions should prompt a review of provider routing configuration:

| Trigger | Threshold | Action |
|---|---|---|
| Provider A cost > 2× Provider B for same quality tier | Sustained 7 days | Review NFR scores; consider routing more traffic to Provider B |
| Cache hit rate drops below 25% for 48 hours | Rolling 48h avg | Lower `similarity_threshold` by 0.02; monitor false positive rate |
| Free/Basic tier daily cost cap hit > 3 days in a row | 3 consecutive days | Review token budget limits; consider reducing `max_tokens` default |
| Cost savings percentage drops below 20% | Rolling 7d avg | Review cache hit rate; check Qdrant health; audit recent routing changes |
| Single provider > 70% of total cost | Any 30d window | Diversify routing; reduce provider concentration risk |

These triggers are reviewed in the weekly steering meeting (C3 §2.1) and actioned via the change control process (C3 §3).

---

## 6. Cost Dashboard Panels

The following panels are added to the `golden-signals.json` Grafana dashboard (C5 §5.1):

| Panel | Type | Metric | Description |
|---|---|---|---|
| Total Cost (24h) | Stat | `SUM(gateway_cost_usd_total)` | Running daily total |
| Cost by Model | Bar chart | `gateway_cost_usd_total` grouped by `model` | Cost distribution across models |
| Cost by Tier | Pie chart | `gateway_cost_usd_total` grouped by `tier` | Cost split by user tier |
| Cost per Request | Time series | `rate(gateway_cost_usd_total[5m]) / rate(gateway_requests_total[5m])` | Unit cost over time |
| Cache Savings (24h) | Stat | Derived from `gateway_cache_hit_total × avg_cost_per_request` | Estimated savings from caching |
| Monthly Forecast | Stat | Last month actual × 1.10 | Budget planning indicator |
| Budget Cap Status | Table | Per-tier `token_budget:{tier}:daily` counters | Tier-level budget consumption |
