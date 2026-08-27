# LLM Gateway — Observability Standards

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §5.2, §5.6  
**Implements Plan C artifact:** C5  
**Trigger condition:** OTel Collector deployed (Sprint 5+)

---

## Table of Contents

1. [OTel Semantic Conventions](#1-otel-semantic-conventions)
2. [Metric Taxonomy](#2-metric-taxonomy)
3. [Log JSON Schema](#3-log-json-schema)
4. [Alert Severity Policy](#4-alert-severity-policy)
5. [Dashboard-as-Code Standards](#5-dashboard-as-code-standards)
6. [Sampling Policy](#6-sampling-policy)

---

## 1. OTel Semantic Conventions

All services instrument using the OpenTelemetry Python SDK. Span naming and attribute conventions below are **mandatory** — deviations block CI merge via OTel lint gate.

### 1.1 Span naming

| Service | Operation | Span name |
|---|---|---|
| Gateway API | Incoming HTTP request | `{http.method} {http.route}` e.g. `POST /v1/chat/completions` |
| Gateway API | Full request lifecycle | `total_request` |
| Gateway API | Auth middleware | `auth.validate` |
| Gateway API | Rate limit check | `rate_limit.check` |
| Gateway API | NFR header parsing | `nfr.parse` |
| Gateway API | Model selection | `model_selection` |
| Gateway API | Cache lookup | `cache_lookup` |
| Gateway API | Cache store | `cache_store` |
| Gateway API | Failover orchestration | `failover_total` |
| Gateway API | Single failover attempt | `failover.attempt.{level}` |
| Provider Adapter | LLM provider call | `llm_call.{provider}.{model}` |
| Queue Consumer | Message processing | `queue.consume` |
| Queue Consumer | Queue wait (derived) | `queue_wait` |
| Config API | Config change | `config.change.{resource_type}` |
| Propagation Worker | Config propagation | `propagation.{change_type}` |
| Analytics API | Metrics query | `analytics.metrics.query` |
| Analytics API | NL→SQL pipeline | `analytics.chat.pipeline` |

### 1.2 Mandatory span attributes

All spans must carry:

```yaml
service.name:       "gateway" | "config-api" | "analytics-api" | "queue-consumer" | "propagation-worker"
service.version:    "{semver}"                     # e.g. "1.1.0"
deployment.environment: "prod" | "staging" | "dev"
```

`total_request` spans additionally carry:

```yaml
http.method:          "POST" | "GET" | "PUT" | "DELETE"
http.route:           "/v1/chat/completions"
http.status_code:     200 | 202 | 400 | 401 | ...
user.id:              "{sha256_of_user_id}"        # hashed; never plaintext
user.tier:            "free" | "basic" | "pro" | "enterprise"
cache.hit:            true | false
cache.similarity:     0.978                        # null when cache.hit=false
model.selected:       "gpt-4-turbo"
provider.selected:    "openai"
selection.reason:     "nfr_weighted_score" | "semantic_cache_hit" | "model_preference"
failover.attempts:    0
queue.id:             "{uuid}"                     # null for sync requests
nfr.latency:          "low" | "medium" | "high"
nfr.cost:             "low" | "medium" | "high"
nfr.accuracy:         "standard" | "high" | "critical"
```

### 1.3 Prohibited span attributes

```yaml
# NEVER add these to any span
messages.content:     # prompt text — DC-C restricted
response.content:     # completion text — DC-D restricted
api_key:              # credentials
contact.email:        # PII
```

Enforced by OTel attribute allow-list in `otel_config.yaml` and CI lint gate.

### 1.4 Context propagation

- **Format:** W3C TraceContext (`traceparent` / `tracestate` headers)
- **Propagation:** All inter-service HTTP calls and AMQP message headers must carry W3C trace context
- **RabbitMQ:** Trace context encoded in message headers as `traceparent` string
- **Sampling:** See §6

---

## 2. Metric Taxonomy

### 2.1 Golden signals (per service)

All services expose a `/metrics` endpoint in Prometheus exposition format.

| Signal | Metric name | Type | Labels |
|---|---|---|---|
| **Latency** | `gateway_request_duration_seconds` | Histogram | `method`, `route`, `status`, `cache_hit`, `tier` |
| **Traffic** | `gateway_requests_total` | Counter | `method`, `route`, `status`, `tier` |
| **Errors** | `gateway_errors_total` | Counter | `error_code`, `tier` |
| **Saturation** | `gateway_active_requests` | Gauge | `tier` |

### 2.2 Domain KPIs

| Metric name | Type | Labels | Description |
|---|---|---|---|
| `gateway_cache_lookup_duration_seconds` | Histogram | `result` (hit/miss) | Cache lookup latency |
| `gateway_cache_hit_total` | Counter | `tier`, `model` | Cache hits |
| `gateway_cache_miss_total` | Counter | `tier`, `model` | Cache misses |
| `gateway_failover_duration_seconds` | Histogram | `level`, `reason` | Failover execution time |
| `gateway_failover_total` | Counter | `level`, `reason`, `final_model` | Failover events |
| `gateway_overhead_duration_seconds` | Histogram | `tier` | Gateway overhead (excl. LLM call) |
| `gateway_llm_call_duration_seconds` | Histogram | `provider`, `model` | LLM provider call latency |
| `gateway_queue_wait_seconds` | Histogram | `tier` | Queue wait time per tier |
| `gateway_queue_depth` | Gauge | `tier` | Current RabbitMQ queue depth per tier |
| `gateway_queue_dead_letter_total` | Counter | `tier` | Messages moved to DLQ |
| `gateway_cost_usd_total` | Counter | `provider`, `model`, `tier` | Cumulative LLM cost |
| `gateway_tokens_total` | Counter | `type` (prompt/completion), `model` | Token consumption |
| `propagation_duration_seconds` | Histogram | `change_type` | Time from DB write to Redis write |
| `propagation_lag_seconds` | Gauge | `change_type` | Current propagation lag |
| `propagation_errors_total` | Counter | `change_type`, `error_type` | Propagation failures |
| `gateway_data_deletions_total` | Counter | `data_class`, `reason` | Retention-driven deletions |

### 2.3 Cardinality budget

High cardinality labels cause Prometheus memory exhaustion. The following rules are **mandatory**:

| Label | Allowed values | Cardinality cap |
|---|---|---|
| `tier` | `free`, `basic`, `pro`, `enterprise` | 4 |
| `model` | Registered model IDs only (from model registry) | ≤ 20 |
| `provider` | `openai`, `anthropic`, `google`, `azure-openai` | ≤ 10 |
| `status` | HTTP status codes | ≤ 15 |
| `route` | Fixed API routes only — **never include path parameters** | ≤ 20 |
| `error_code` | Defined error codes from API contract | ≤ 20 |

**Prohibited labels:** `user_id`, `queue_id`, `request_id`, `api_key_prefix` — these are unbounded and must never be metric labels. Use OTel trace attributes instead.

---

## 3. Log JSON Schema

All services emit structured JSON logs to stdout, collected by the OTel Collector and forwarded to CloudWatch Logs.

### 3.1 Base schema (all log entries)

```json
{
  "timestamp":    "2026-08-27T14:32:00.123Z",
  "level":        "DEBUG | INFO | WARN | ERROR | FATAL",
  "service":      "gateway | config-api | analytics-api | queue-consumer | propagation-worker",
  "version":      "1.1.0",
  "environment":  "prod | staging | dev",
  "request_id":   "uuid-v4",
  "trace_id":     "otel-trace-id-hex",
  "span_id":      "otel-span-id-hex",
  "event_type":   "see §3.2",
  "message":      "human-readable summary",
  "data":         {}
}
```

### 3.2 Event types and required `data` fields

| `event_type` | Required `data` fields | Log level |
|---|---|---|
| `api_request` | `method`, `route`, `status`, `latency_ms`, `tier`, `cache_hit` | INFO |
| `api_request_error` | `method`, `route`, `status`, `error_code`, `latency_ms` | ERROR |
| `auth_failure` | `reason` (`invalid_api_key`/`revoked`/`expired`), `api_key_prefix`, `ip` | WARN |
| `rate_limit_hit` | `user_id_hash`, `tier`, `limit`, `count` | INFO |
| `quota_exhausted` | `user_id_hash`, `tier`, `daily_limit`, `daily_used` | WARN |
| `cache_hit` | `similarity_score`, `cache_age_seconds`, `model` | INFO |
| `cache_miss` | `similarity_score`, `model` | INFO |
| `cache_store` | `model`, `cost_usd` | INFO |
| `failover` | `level`, `failed_provider`, `failed_model`, `reason`, `next_provider` | WARN |
| `failover_exhausted` | `failed_providers` (list), `final_error_code` | ERROR |
| `queue_enqueue` | `queue_id`, `tier`, `priority`, `ttl_seconds` | INFO |
| `queue_consume` | `queue_id`, `tier`, `queue_wait_ms` | INFO |
| `queue_dead_letter` | `queue_id`, `tier`, `reason` | WARN |
| `config_change` | `resource_type`, `version`, `change_reason` | INFO |
| `propagation_complete` | `change_type`, `version`, `duration_ms` | INFO |
| `propagation_error` | `change_type`, `error_type`, `error_message` | ERROR |
| `security_event` | `event_subtype`, `actor_ip`, `reason` | WARN or ERROR |
| `admin_action` | `action_type`, `resource_type`, `resource_id`, `actor_role` | INFO |

### 3.3 Redaction rules

The log middleware applies redaction **before** any field is serialised:

```python
REDACTED_FIELDS = {
    "messages",           # prompt content
    "content",            # completion content
    "response_payload",   # cached response
    "api_key",            # credentials
    "password",           # credentials
    "contact_email",      # PII — hash before log
    "display_name",       # PII — omit from logs
}

def redact(obj: dict) -> dict:
    return {
        k: "[REDACTED]" if k in REDACTED_FIELDS else
           sha256(v) if k == "contact_email" else
           redact(v) if isinstance(v, dict) else v
        for k, v in obj.items()
    }
```

### 3.4 Log group routing

| Log group | Source | Retention |
|---|---|---|
| `/llm-gateway/access` | `event_type: api_request*` | 90 days |
| `/llm-gateway/audit` | `event_type: admin_action, config_change, security_event, auth_failure` | 7 years |
| `/llm-gateway/errors` | `level: ERROR | FATAL` | 180 days |
| `/llm-gateway/queue` | `event_type: queue_*` | 90 days |
| `/llm-gateway/propagation` | `event_type: propagation_*` | 90 days |

---

## 4. Alert Severity Policy

### 4.1 Severity routing

| Severity | PagerDuty | Slack channel | Response time |
|---|---|---|---|
| **Sev-1** | Page on-call immediately (24/7) | `#incidents` (auto-posted) | Acknowledge within 5 min |
| **Sev-2** | Notify on-call (non-paging) | `#alerts-sev2` | Investigate within 30 min |
| **Sev-3** | — | `#alerts-sev3` | Investigate within 4 hours |
| **Advisory** | — | `#platform-monitoring` | Next business day |

### 4.2 Alert types and default severity

| Alert condition | Default severity | SLO reference |
|---|---|---|
| Availability < 99.9% for > 1 min | Sev-1 | SLO-08 |
| Error rate > 1% for > 2 min | Sev-1 | SLO-09 |
| Config propagation lag > 30s | Sev-1 | SLO-11 |
| Any `data_exported` audit event | Sev-1 | C4 §7.1 |
| Any `legal_hold_*` audit event | Sev-1 | C4 §8 |
| SLO burn rate > 14× (1h window) | Sev-1 | C2 §2.1 |
| Cached latency P95 > 1,000ms | Sev-2 | SLO-01 |
| Uncached latency P95 > 4,000ms | Sev-2 | SLO-02 |
| Error rate 0.1–1% for > 5 min | Sev-2 | SLO-09 |
| SLO burn rate > 6× (6h window) | Sev-2 | C2 §2.1 |
| RabbitMQ queue depth > 500 any tier | Sev-2 | SLO-07 |
| Propagation worker not Ready > 120s | Sev-2 | B4 §7.2 |
| Any `cache_content_accessed` spike | Sev-2 | C4 §7.1 |
| Single SLO advisory burn rate | Advisory | C2 §2.1 |
| Dependency CVE (High severity) | Sev-2 | A4 §9 |
| Dependency CVE (Critical severity) | Sev-1 | A4 §9 |

### 4.3 Alert deduplication

AlertManager grouping rules:
- Group by `alertname` + `slo` + `service` within a 5-minute window
- Repeat interval: Sev-1 every 15 minutes; Sev-2 every 1 hour; Sev-3 every 4 hours
- Resolve notification sent when alert clears

---

## 5. Dashboard-as-Code Standards

### 5.1 File locations (monorepo)

```
apps/server/monitoring/
├── dashboards/
│   ├── slo-overview.json          # SLO burn rates + availability
│   ├── golden-signals.json        # RPS, latency, errors, saturation per service
│   ├── queue-operations.json      # Queue depth, wait time, DLQ, consumer count
│   ├── cache-performance.json     # Hit rate, similarity distribution, cost savings
│   ├── provider-health.json       # Per-provider latency, error rate, circuit breaker state
│   ├── config-propagation.json    # Propagation lag, worker health
│   └── security-audit.json       # Auth failures, rate limit hits, admin actions
├── alerts/
│   ├── slo-alerts.yaml
│   ├── security-alerts.yaml
│   ├── infrastructure-alerts.yaml
│   └── data-governance-alerts.yaml
└── recording-rules/
    └── slo-recording-rules.yaml   # Pre-computed SLO ratio metrics for performance
```

### 5.2 Dashboard commit standards

- All Grafana dashboards are JSON files committed to Git (source of truth)
- Dashboard UIDs are stable and version-controlled; never allow Grafana to auto-generate UIDs
- Dashboards are deployed via Grafana provisioning ConfigMap in K8s
- Every dashboard must have a `description` field explaining its purpose and intended audience
- Variable templates used for `environment` and `time_range`; hardcoded values are prohibited
- `CI gate`: `grafana-dashboard-lint` runs on every PR touching `monitoring/dashboards/`

### 5.3 Recording rules

Pre-compute SLO ratio metrics every 1 minute to avoid expensive instant queries in dashboards:

```yaml
groups:
  - name: slo_recording_rules
    interval: 1m
    rules:
      - record: job:gateway_availability:ratio_rate5m
        expr: |
          1 - (
            rate(gateway_requests_total{status=~"5.."}[5m])
            / rate(gateway_requests_total[5m])
          )

      - record: job:gateway_cached_latency_p95:ratio_rate5m
        expr: |
          histogram_quantile(0.95,
            rate(gateway_request_duration_seconds_bucket{cache_hit="true"}[5m])
          )
```

---

## 6. Sampling Policy

| Traffic class | Sampling strategy | Rate |
|---|---|---|
| Error responses (5xx) | Always sample | 100% |
| Sev-1 alert firing | Always sample | 100% |
| Authenticated requests (normal) | Head-based probabilistic | 5% |
| Queue consumer operations | Head-based probabilistic | 10% |
| Config propagation events | Always sample | 100% |
| Analytics chat pipeline | Head-based probabilistic | 20% |
| Health check endpoint | Never sample | 0% |

**Implementation:** OTel Collector tail-sampling processor with the above rules. Head-based sampling decision made at gateway entry; propagated via W3C `tracestate` header so all downstream spans inherit the decision.

Sampled traces forwarded to Jaeger (in-cluster) and AWS X-Ray (for cross-account visibility).
