# ADR-007: Observability Stack Selection

**Status:** Accepted  
**Date:** 2026-08-27  
**Deciders:** Platform Lead, DevOps Lead, System Architect  
**RFP reference:** §5.2 (mandatory: Prometheus-compatible metrics, Grafana, OpenTelemetry, centralised structured logging)

---

## Context

The RFP mandates Prometheus-compatible metrics and Grafana dashboards. It does not mandate a specific distributed tracing backend or log aggregation platform. This ADR documents the rationale for the full observability stack selection, closing the gap identified in evaluation finding I-06.

Components requiring a decision:
1. **Distributed tracing backend** — where OTel traces are stored and queried
2. **Log aggregation** — where structured JSON logs are centralised
3. **Metrics pipeline** — how Prometheus metrics are collected and retained
4. **Alerting** — how alerts are routed

---

## Decisions

### 1. Distributed Tracing — Jaeger (in-cluster) + AWS X-Ray (cross-account)

**Decision:** Deploy Jaeger as the primary in-cluster trace store. Forward sampled traces to AWS X-Ray for cross-account visibility and long-term retention.

| Factor | Jaeger | AWS X-Ray | Tempo (Grafana) |
|---|---|---|---|
| OTel OTLP native ingestion | ✅ | ✅ | ✅ |
| Self-hosted / no egress cost | ✅ | ❌ (pay-per-trace) | ✅ |
| Grafana datasource plugin | ✅ | ✅ | ✅ (native) |
| AWS-native IAM integration | ❌ | ✅ | ❌ |
| Cross-account visibility | ❌ | ✅ | ❌ |
| Operational complexity | Medium | Low (managed) | Low |
| Cost at 5% sampling rate | Low (EKS storage) | Low (~$5/million traces) | Low |

**Rationale:** Jaeger provides a zero-egress-cost primary store for day-to-day debugging within the cluster. X-Ray provides AWS-managed long-term retention and cross-account visibility for production incidents without needing to operate Jaeger storage at scale. Tempo was considered but adds a Grafana Cloud dependency; keeping tracing in-cluster and on AWS is preferred.

**Consequences:**
- OTel Collector configured with two exporters: `jaeger` (OTLP gRPC) and `awsxray` (AWS X-Ray SDK exporter).
- Jaeger deployed as a single-replica in-cluster service (not HA — traces are ephemeral debugging aids, not durable records).
- X-Ray traces retained 30 days (AWS default).

---

### 2. Log Aggregation — AWS CloudWatch Logs

**Decision:** Use AWS CloudWatch Logs as the sole log aggregation platform.

| Factor | CloudWatch Logs | Elasticsearch/OpenSearch | Loki (Grafana) |
|---|---|---|---|
| AWS-native (no egress) | ✅ | ❌ | ❌ |
| Managed service (no ops) | ✅ | ❌ | ⚠️ (managed via Grafana Cloud) |
| CloudWatch Insights query | ✅ | ❌ | ❌ |
| KMS encryption native | ✅ | ❌ | ❌ |
| Grafana datasource plugin | ✅ | ✅ | ✅ |
| 7-year retention (audit logs) | ✅ (configurable) | ❌ (cost-prohibitive) | ❌ |
| Cost at ~10GB/day | Moderate (~$50/month) | High (self-hosted) | Low (if self-hosted) |

**Rationale:** CloudWatch Logs is the natural choice for an AWS-native deployment. KMS encryption for audit log groups satisfies the AES-256 at-rest requirement without additional tooling. CloudWatch Insights handles ad-hoc log queries. 7-year audit log retention is supported natively. Loki was attractive for cost reasons but adds a dependency on either self-hosting or Grafana Cloud; CloudWatch removes that dependency.

**Consequences:**
- All services log to stdout; the OTel Collector's `awscloudwatchlogs` exporter forwards structured JSON logs to the appropriate CloudWatch log group.
- CloudWatch Logs Insights used for ad-hoc queries; Grafana CloudWatch datasource for dashboard integration.
- Log group KMS encryption enabled on all groups in `llm-gateway` namespace.

---

### 3. Metrics Pipeline — kube-prometheus-stack (Prometheus + Grafana)

**Decision:** Use the `kube-prometheus-stack` Helm chart as the metrics collection and dashboarding platform. This is mandated by RFP §5.2.

| Component | Selection | Reason |
|---|---|---|
| Metrics collection | Prometheus (via kube-prometheus-stack) | RFP mandated |
| Dashboarding | Grafana (via kube-prometheus-stack) | RFP mandated |
| Long-term storage | Prometheus local storage (15-day retention) | Sufficient for SLO burn rate windows |
| KEDA metrics | Prometheus adapter + KEDA built-in metrics | KEDA ScaledObject reads from Prometheus |
| RabbitMQ metrics | `rabbitmq-prometheus` plugin + ServiceMonitor | Native Prometheus exposition from RabbitMQ |

**Rationale:** kube-prometheus-stack bundles Prometheus Operator, Grafana, AlertManager, kube-state-metrics, and node-exporter in a single Helm chart. This minimises operational overhead and provides the full RFP-mandated stack out of the box.

**Consequences:**
- 15-day Prometheus retention covers all SLO burn-rate calculation windows (longest window: 72h in C1 + standard 30-day error budget visualisation via recording rules).
- Recording rules (C5 §5.3) pre-compute SLO ratio metrics every 1 minute to keep Grafana queries fast.
- AlertManager configured with PagerDuty and Slack receivers per C3 §6.1.

---

### 4. Alerting — AlertManager (primary) + CloudWatch Alarms (AWS-specific)

**Decision:** Use Prometheus AlertManager for all application-level SLO and operational alerts. Use CloudWatch Alarms for AWS-infrastructure-specific alerts (RDS, ElastiCache, EKS node health) and data governance anomaly detection.

**Rationale:** AlertManager natively integrates with Prometheus recording rules and burn-rate alerts (C2 §4). CloudWatch Alarms are better suited for AWS managed service metrics (RDS CPU, ElastiCache memory, EKS node group capacity) which are not scraped by Prometheus. CloudWatch is also required for the data governance anomaly detection alarms (C4 §7) which operate on CloudWatch log metric filters.

**Consequences:**
- Dual alerting plane: AlertManager (application) + CloudWatch (infrastructure).
- PagerDuty integration configured on both; deduplication handled at PagerDuty level.
- Alert routing documented in C5 §4.1.

---

## Summary

| Component | Selection |
|---|---|
| Distributed tracing | Jaeger (in-cluster) + AWS X-Ray (cross-account) |
| Log aggregation | AWS CloudWatch Logs |
| Metrics collection | Prometheus (kube-prometheus-stack) |
| Dashboarding | Grafana (kube-prometheus-stack) |
| Alerting | AlertManager (application) + CloudWatch Alarms (infrastructure) |
| OTel backend | OTel Collector with OTLP → Jaeger + X-Ray + CloudWatch exporters |
