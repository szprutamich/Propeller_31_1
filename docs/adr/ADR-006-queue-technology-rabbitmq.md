# ADR-006: Queue Technology — RabbitMQ

**Status:** Accepted  
**Date:** 2026-08-27  
**Supersedes:** Open question in `LLM_Gateway_Architecture_Solution_Proposal_V1.0.md` §4.1  
**Deciders:** System Architect, DevOps Lead

---

## Context

The architecture requires an asynchronous request queue to satisfy RFP §4.4 and §5.3:

- Accept overflow requests that would exceed provider rate limits and return `202 Queued`
- Support four priority tiers: Enterprise > Pro > Basic > Free
- Guarantee at-least-once delivery with idempotency enforced at the consumer layer
- Support dead-letter routing for requests exceeding maximum queue wait time
- Expose queue depth and consumer lag metrics to Prometheus
- Run reliably in Kubernetes with an available operator

The proposal V1.0 listed `Redis Streams / RabbitMQ (final decision in delivery)` without decision criteria. This ADR closes that decision.

---

## Decision

**Use RabbitMQ** as the queue and messaging platform for all async request handling.

### Configuration baseline

| Parameter | Value | Rationale |
|---|---|---|
| Protocol | AMQP 0-9-1 | Native RabbitMQ; well-supported by `aio-pika` (Python async client) |
| Priority queues | 4 priority levels (1=Free, 5=Basic, 10=Pro, 20=Enterprise) | Native `x-max-priority` queue argument |
| Exchange type | Direct exchange per priority tier | Simple, deterministic routing; no topic overhead needed |
| Dead-letter exchange (DLX) | One DLX per priority tier | Captures expired/failed messages with original metadata |
| Message TTL | 30 seconds default (configurable at runtime via Config UI) | Aligns with RFP §4.4 / AC-4.6 baseline recommendation |
| Persistence | Durable queues + persistent messages | Survives broker restart; required for operational state durability (RFP §5.4.7) |
| Acknowledgement mode | Manual `ack` after successful LLM response stored | Prevents message loss on consumer crash |
| Consumer scaling | KEDA `RabbitMQTrigger` scaler on Kubernetes | Scale-up within 60s of queue depth threshold (AC-4.3) |
| Idempotency | `Idempotency-Key` stored in message header; checked against Redis SET before processing | Prevents duplicate LLM calls on client retry |
| Management UI | RabbitMQ Management Plugin | Queue depth, consumer count, message rates visible in ops dashboard |
| Metrics | Prometheus RabbitMQ Exporter (`kube-prometheus-stack`) | Feeds SLO dashboard and KEDA autoscaler |
| Kubernetes operator | RabbitMQ Cluster Operator (VMware Tanzu) | Declarative cluster management, rolling upgrades, HA |

### Queue topology

```
Producers (Gateway API)
        │
        ▼
┌────────────────────────────────────┐
│  Direct Exchange: llm.gateway.main │
└────────┬──────┬──────┬─────────────┘
         │      │      │
   Priority 20  10     5      1
         │      │      │      │
    ┌────▼──┐ ┌─▼──┐ ┌─▼──┐ ┌▼────┐
    │  ENT  │ │ PRO│ │ BAS│ │FREE │  ← Durable priority queues
    └───┬───┘ └─┬──┘ └─┬──┘ └──┬──┘
        │       │       │       │
        └───────┴───┬───┴───────┘
                    │
            ┌───────▼────────┐
            │ Consumer Pool  │  ← Auto-scaled via KEDA
            │ (LLM Workers)  │
            └───────┬────────┘
                    │ on TTL expiry / max retries
                    ▼
    ┌───────────────────────────────┐
    │  Dead-Letter Exchange (DLX)   │
    └───────────────┬───────────────┘
                    ▼
    ┌───────────────────────────────┐
    │  Dead-Letter Queues (per tier)│  ← Alerting + replay API
    └───────────────────────────────┘
```

### Message schema

```json
{
  "message_id": "uuid-v4",
  "idempotency_key": "client-provided or gateway-generated",
  "queue_id": "uuid-v4 (returned to client in 202 response)",
  "enqueued_at": "ISO-8601 timestamp",
  "tier": "free | basic | pro | enterprise",
  "priority": 1,
  "ttl_seconds": 30,
  "retry_count": 0,
  "max_retries": 3,
  "payload": {
    "request_body": { },
    "nfr_headers": { },
    "api_key_hash": "sha256-hash",
    "user_id": "uuid"
  },
  "status": "queued | processing | completed | failed | expired | dead_lettered"
}
```

---

## Alternatives Considered

### Option A: Redis Streams

| Factor | Assessment |
|---|---|
| Priority queues | ❌ Not native — requires multiple streams + consumer-side priority merge logic |
| Dead-letter handling | ❌ No native DLX — requires custom implementation |
| Persistence | ✅ AOF/RDB persistence available |
| Kubernetes operator | ✅ Redis Operator available |
| Ops familiarity | ✅ Redis already in the stack (hot state store) |
| Message TTL per message | ❌ No native per-message TTL on Streams |
| Metric export | ✅ Redis Exporter for Prometheus |
| Consumer group scaling | ⚠️ Manual consumer group management; no native KEDA trigger maturity for Streams |

Redis Streams was rejected because:
1. Priority queuing requires bespoke merge logic that adds implementation risk.
2. No native per-message TTL defeats the dead-letter/expiry contract (AC-4.6).
3. KEDA support for Redis Streams is less mature than the RabbitMQ trigger.
4. Adding queue responsibility to Redis risks operational coupling between hot-state and async-queue concerns.

### Option B: Apache Kafka

Kafka is purpose-built for high-throughput log streaming, not task queue semantics. Consumer offset management, partition assignment, and lack of native message deletion make it a poor fit for a request queue with TTL, priority, and per-message state lifecycle.

---

## Consequences

### Positive
- Native priority queue support with `x-max-priority` eliminates custom tier-merge logic.
- Native DLX/DLQ satisfies AC-4.6 dead-letter and replay requirements with zero custom code.
- Manual `ack` mode gives exactly-once processing semantics when combined with idempotency key check.
- RabbitMQ Cluster Operator simplifies HA, rolling upgrades, and certificate rotation in Kubernetes.
- KEDA `RabbitMQTrigger` is production-proven for scale-out based on queue depth.
- Management Plugin provides immediate operational visibility without additional tooling.

### Negative / Mitigations
- **Additional infra component:** RabbitMQ is a new component alongside Redis. Mitigation: RabbitMQ Cluster Operator reduces operational overhead; runbook will cover restart, scaling, and credential rotation.
- **AMQP learning curve for team members unfamiliar with it:** Mitigation: `aio-pika` provides a clean async Python API; team plan includes a brief AMQP onboarding session in Sprint 1.
- **Memory pressure under burst load:** Mitigation: configure `x-overflow: reject-publish` on queues with memory high-watermark alarm; consumers auto-scale to drain before overflow.

---

## Implementation Notes for Sprint 1–2

- Deploy RabbitMQ via `rabbitmq-cluster-operator` Helm chart into the `llm-gateway` namespace.
- Define 4 durable queues (`llm.queue.enterprise`, `llm.queue.pro`, `llm.queue.basic`, `llm.queue.free`) with corresponding DLX bindings.
- Configure KEDA `ScaledObject` targeting `llm.queue.*` depth > configurable threshold (default: 100 messages).
- Store `Idempotency-Key → queue_id` mapping in Redis with 5-minute TTL to handle client retries.
- Expose queue depth metrics via RabbitMQ Prometheus Exporter; add to Grafana SLO dashboard.
