# LLM Gateway — Deployment Architecture View

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §5.1, §5.2, §5.6  
**Implements Plan B artifact:** B3  

> This document specifies the Kubernetes deployment topology, resource model, scaling policy,  
> networking, and failure isolation domains for the LLM Gateway Platform on AWS EKS  
> (single region, multi-AZ — per Q7 answer).

---

## Table of Contents

1. [Cluster Topology](#1-cluster-topology)
2. [Namespace and Service Inventory](#2-namespace-and-service-inventory)
3. [Deployment Specifications](#3-deployment-specifications)
4. [HPA and KEDA Scaling Policy](#4-hpa-and-keda-scaling-policy)
5. [Networking and Ingress](#5-networking-and-ingress)
6. [Health Probes](#6-health-probes)
7. [Failure Isolation Domains](#7-failure-isolation-domains)
8. [Node Group Configuration](#8-node-group-configuration)
9. [Resource Summary Table](#9-resource-summary-table)

---

## 1. Cluster Topology

```
AWS Region: {selected-region}
│
├── VPC: 10.0.0.0/16
│   ├── AZ-A  10.0.1.0/24 (private) / 10.0.10.0/24 (public)
│   ├── AZ-B  10.0.2.0/24 (private) / 10.0.11.0/24 (public)
│   └── AZ-C  10.0.3.0/24 (private) / 10.0.12.0/24 (public)
│
├── AWS ALB (internet-facing, TLS 1.3, ACM cert)
│   └── routes: /v1/* → EKS Service: gateway-svc (NodePort)
│
├── EKS Cluster: llm-gateway-prod
│   ├── Node Group: gateway-ng  (m6i.2xlarge × 3, one per AZ)
│   ├── Node Group: worker-ng   (m6i.xlarge  × 3, one per AZ)
│   └── Node Group: infra-ng    (m6i.large   × 3, one per AZ)
│
├── AWS RDS PostgreSQL 15 (Multi-AZ)
│   ├── Primary:  AZ-A
│   └── Standby:  AZ-B (auto-failover < 60s)
│
├── AWS ElastiCache Redis 7 (cluster mode disabled, Multi-AZ)
│   ├── Primary:  AZ-A
│   ├── Replica:  AZ-B
│   └── Replica:  AZ-C
│
├── RabbitMQ Cluster (3-node quorum, via K8s Operator)
│   ├── Node 1:   AZ-A (infra-ng)
│   ├── Node 2:   AZ-B (infra-ng)
│   └── Node 3:   AZ-C (infra-ng)
│
├── Qdrant (single-node v1, EBS gp3 volume)
│   └── AZ-A (infra-ng) — Phase C: evaluate Qdrant cluster mode
│
├── AWS Secrets Manager  (VPC endpoint — no public internet path)
├── AWS ECR              (container image registry)
├── AWS KMS              (one CMK per data store)
└── Amazon CloudWatch    (logs + metrics + alarms)
```

---

## 2. Namespace and Service Inventory

All gateway workloads run in the `llm-gateway` namespace. Supporting infrastructure runs in `llm-infra`.

| Namespace | Workload | Kind | Exposes |
|---|---|---|---|
| `llm-gateway` | `gateway` | Deployment | `:8000` (HTTP API) |
| `llm-gateway` | `config-api` | Deployment | `:8001` (HTTP API) |
| `llm-gateway` | `analytics-api` | Deployment | `:8002` (HTTP API) |
| `llm-gateway` | `queue-consumer` | Deployment | — (AMQP consumer) |
| `llm-gateway` | `propagation-worker` | Deployment | — (Redis subscriber) |
| `llm-gateway` | `health-check-worker` | Deployment | — (cron-style loop) |
| `llm-gateway` | `retention-cleanup` | CronJob | — (nightly 02:00 UTC) |
| `llm-infra` | `rabbitmq` | RabbitmqCluster (CRD) | `:5672` AMQP, `:15672` mgmt |
| `llm-infra` | `qdrant` | StatefulSet | `:6333` HTTP, `:6334` gRPC |
| `llm-infra` | `otel-collector` | Deployment | `:4317` gRPC, `:4318` HTTP |
| `monitoring` | `prometheus` | Deployment (kube-prometheus-stack) | `:9090` |
| `monitoring` | `grafana` | Deployment | `:3000` |

---

## 3. Deployment Specifications

### 3.1 Gateway API (`gateway`)

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: gateway
  namespace: llm-gateway
spec:
  replicas: 3          # baseline; HPA scales 3–20
  selector:
    matchLabels:
      app: gateway
  template:
    metadata:
      labels:
        app: gateway
      annotations:
        prometheus.io/scrape: "true"
        prometheus.io/port: "9090"
        prometheus.io/path: "/metrics"
    spec:
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels:
              app: gateway
      affinity:
        podAntiAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
            - labelSelector:
                matchLabels:
                  app: gateway
              topologyKey: kubernetes.io/hostname   # max 1 pod per node
      containers:
        - name: gateway
          image: {ECR_REPO}/llm-gateway:${VERSION}
          ports:
            - containerPort: 8000
            - containerPort: 9090   # Prometheus metrics
          env:
            - name: POSTGRES_DSN
              valueFrom:
                secretKeyRef:
                  name: llm-gateway-db
                  key: dsn
            - name: REDIS_URL
              valueFrom:
                secretKeyRef:
                  name: llm-gateway-redis
                  key: url
            - name: RABBITMQ_URL
              valueFrom:
                secretKeyRef:
                  name: llm-gateway-rabbitmq
                  key: amqps_url
            - name: QDRANT_URL
              value: "http://qdrant.llm-infra.svc.cluster.local:6333"
            - name: LOG_LEVEL
              value: "INFO"
            - name: OTEL_EXPORTER_OTLP_ENDPOINT
              value: "http://otel-collector.llm-infra.svc.cluster.local:4318"
          resources:
            requests:
              cpu: "500m"
              memory: "512Mi"
            limits:
              cpu: "2000m"
              memory: "1Gi"
          livenessProbe:
            httpGet:
              path: /v1/health
              port: 8000
            initialDelaySeconds: 10
            periodSeconds: 15
            failureThreshold: 3
          readinessProbe:
            httpGet:
              path: /v1/health
              port: 8000
            initialDelaySeconds: 5
            periodSeconds: 10
            failureThreshold: 2
          startupProbe:
            httpGet:
              path: /v1/health
              port: 8000
            failureThreshold: 12
            periodSeconds: 5    # 60s max startup time
      terminationGracePeriodSeconds: 30
```

### 3.2 Queue Consumer (`queue-consumer`)

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: queue-consumer
  namespace: llm-gateway
spec:
  replicas: 2          # baseline; KEDA scales 2–30
  selector:
    matchLabels:
      app: queue-consumer
  template:
    metadata:
      labels:
        app: queue-consumer
    spec:
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: ScheduleAnyway
          labelSelector:
            matchLabels:
              app: queue-consumer
      containers:
        - name: consumer
          image: {ECR_REPO}/llm-gateway-consumer:${VERSION}
          env:
            - name: RABBITMQ_URL
              valueFrom:
                secretKeyRef:
                  name: llm-gateway-rabbitmq
                  key: amqps_url
            - name: POSTGRES_DSN
              valueFrom:
                secretKeyRef:
                  name: llm-gateway-db
                  key: dsn
            - name: REDIS_URL
              valueFrom:
                secretKeyRef:
                  name: llm-gateway-redis
                  key: url
            - name: QUEUE_PREFETCH_COUNT
              value: "1"           # process one message at a time; safe for LLM calls
          resources:
            requests:
              cpu: "250m"
              memory: "256Mi"
            limits:
              cpu: "1000m"
              memory: "512Mi"
          livenessProbe:
            exec:
              command: ["python", "-c", "import sys; sys.exit(0)"]
            periodSeconds: 30
            failureThreshold: 3
      terminationGracePeriodSeconds: 60   # allow in-flight LLM call to complete
```

### 3.3 Config API (`config-api`)

```yaml
# Reduced spec — key differences from gateway
spec:
  replicas: 2          # lower traffic; no HPA required
  template:
    spec:
      containers:
        - name: config-api
          image: {ECR_REPO}/llm-gateway-config:${VERSION}
          ports:
            - containerPort: 8001
          resources:
            requests:
              cpu: "250m"
              memory: "256Mi"
            limits:
              cpu: "1000m"
              memory: "512Mi"
          livenessProbe:
            httpGet: { path: /v1/health, port: 8001 }
            periodSeconds: 15
          readinessProbe:
            httpGet: { path: /v1/health, port: 8001 }
            periodSeconds: 10
```

### 3.4 Analytics API (`analytics-api`)

```yaml
spec:
  replicas: 2
  template:
    spec:
      containers:
        - name: analytics-api
          image: {ECR_REPO}/llm-gateway-analytics:${VERSION}
          ports:
            - containerPort: 8002
          resources:
            requests:
              cpu: "500m"
              memory: "512Mi"
            limits:
              cpu: "2000m"
              memory: "2Gi"     # higher memory for NL→SQL LLM calls
          livenessProbe:
            httpGet: { path: /health, port: 8002 }
            periodSeconds: 15
          readinessProbe:
            httpGet: { path: /health, port: 8002 }
            periodSeconds: 10
```

### 3.5 Propagation Worker (`propagation-worker`)

```yaml
spec:
  replicas: 1           # singleton; leader election not required (Redis pub/sub fan-out handles multi-instance)
  template:
    spec:
      containers:
        - name: propagation-worker
          image: {ECR_REPO}/llm-gateway-worker:${VERSION}
          args: ["--mode", "propagation"]
          resources:
            requests:
              cpu: "100m"
              memory: "128Mi"
            limits:
              cpu: "500m"
              memory: "256Mi"
```

### 3.6 Retention Cleanup (`retention-cleanup`)

```yaml
apiVersion: batch/v1
kind: CronJob
metadata:
  name: retention-cleanup
  namespace: llm-gateway
spec:
  schedule: "0 2 * * *"          # 02:00 UTC nightly
  concurrencyPolicy: Forbid       # never run two instances simultaneously
  jobTemplate:
    spec:
      template:
        spec:
          restartPolicy: OnFailure
          containers:
            - name: cleanup
              image: {ECR_REPO}/llm-gateway-worker:${VERSION}
              args: ["--mode", "retention-cleanup"]
              resources:
                requests:
                  cpu: "500m"
                  memory: "256Mi"
                limits:
                  cpu: "1000m"
                  memory: "512Mi"
```

---

## 4. HPA and KEDA Scaling Policy

### 4.1 Gateway HPA

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: gateway-hpa
  namespace: llm-gateway
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: gateway
  minReplicas: 3
  maxReplicas: 20
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 60    # scale up at 60% CPU
    - type: Resource
      resource:
        name: memory
        target:
          type: Utilization
          averageUtilization: 70
  behavior:
    scaleUp:
      stabilizationWindowSeconds: 30     # react quickly to traffic spikes
      policies:
        - type: Pods
          value: 4
          periodSeconds: 60
    scaleDown:
      stabilizationWindowSeconds: 300    # 5-minute cooldown before scale-down
      policies:
        - type: Pods
          value: 1
          periodSeconds: 60
```

### 4.2 Queue Consumer KEDA ScaledObject

```yaml
apiVersion: keda.sh/v1alpha1
kind: ScaledObject
metadata:
  name: queue-consumer-scaler
  namespace: llm-gateway
spec:
  scaleTargetRef:
    name: queue-consumer
  minReplicaCount: 2
  maxReplicaCount: 30
  pollingInterval: 15          # check queue depth every 15 seconds
  cooldownPeriod: 120          # 2-minute cooldown after scale-down
  triggers:
    - type: rabbitmq
      metadata:
        protocol: amqp
        queueName: llm.queue.enterprise
        mode: QueueLength
        value: "10"            # 1 consumer per 10 enterprise messages
      authenticationRef:
        name: rabbitmq-trigger-auth
    - type: rabbitmq
      metadata:
        protocol: amqp
        queueName: llm.queue.pro
        mode: QueueLength
        value: "20"
      authenticationRef:
        name: rabbitmq-trigger-auth
    - type: rabbitmq
      metadata:
        protocol: amqp
        queueName: llm.queue.basic
        mode: QueueLength
        value: "50"
      authenticationRef:
        name: rabbitmq-trigger-auth
    - type: rabbitmq
      metadata:
        protocol: amqp
        queueName: llm.queue.free
        mode: QueueLength
        value: "100"
      authenticationRef:
        name: rabbitmq-trigger-auth
---
apiVersion: keda.sh/v1alpha1
kind: TriggerAuthentication
metadata:
  name: rabbitmq-trigger-auth
  namespace: llm-gateway
spec:
  secretTargetRef:
    - parameter: host
      name: llm-gateway-rabbitmq
      key: amqps_url
```

### 4.3 Pod Disruption Budgets

```yaml
# Gateway — always keep at least 2 pods available during disruptions
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: gateway-pdb
  namespace: llm-gateway
spec:
  minAvailable: 2
  selector:
    matchLabels:
      app: gateway
---
# Consumer — always keep at least 1 pod available
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: consumer-pdb
  namespace: llm-gateway
spec:
  minAvailable: 1
  selector:
    matchLabels:
      app: queue-consumer
```

---

## 5. Networking and Ingress

### 5.1 AWS ALB Ingress

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: gateway-ingress
  namespace: llm-gateway
  annotations:
    kubernetes.io/ingress.class: alb
    alb.ingress.kubernetes.io/scheme: internet-facing
    alb.ingress.kubernetes.io/target-type: ip
    alb.ingress.kubernetes.io/certificate-arn: ${ACM_CERT_ARN}
    alb.ingress.kubernetes.io/ssl-policy: ELBSecurityPolicy-TLS13-1-2-2021-06
    alb.ingress.kubernetes.io/listen-ports: '[{"HTTP":80},{"HTTPS":443}]'
    alb.ingress.kubernetes.io/actions.ssl-redirect: >
      {"Type":"redirect","RedirectConfig":{"Protocol":"HTTPS","Port":"443","StatusCode":"HTTP_301"}}
    alb.ingress.kubernetes.io/healthcheck-path: /v1/health
    alb.ingress.kubernetes.io/healthcheck-interval-seconds: "15"
    alb.ingress.kubernetes.io/healthy-threshold-count: "2"
    alb.ingress.kubernetes.io/unhealthy-threshold-count: "3"
spec:
  rules:
    - host: api.llm-gateway.internal
      http:
        paths:
          - path: /v1
            pathType: Prefix
            backend:
              service:
                name: gateway-svc
                port:
                  number: 8000
          - path: /v1/analytics
            pathType: Prefix
            backend:
              service:
                name: analytics-api-svc
                port:
                  number: 8002
```

### 5.2 NetworkPolicy

```yaml
# Gateway pods: allow inbound from ALB only; allow outbound to Redis, RDS, RabbitMQ, Qdrant, providers
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: gateway-netpol
  namespace: llm-gateway
spec:
  podSelector:
    matchLabels:
      app: gateway
  policyTypes:
    - Ingress
    - Egress
  ingress:
    - from:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: kube-system   # ALB controller
      ports:
        - port: 8000
        - port: 9090   # Prometheus scrape
  egress:
    - to:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: llm-infra
      ports:
        - port: 6333   # Qdrant
        - port: 5672   # RabbitMQ AMQP (internal — upgrade to AMQPS in prod)
        - port: 4318   # OTel collector
    - to: []           # allow outbound to RDS, ElastiCache, AWS SM (via VPC endpoints), LLM providers
      ports:
        - port: 5432   # PostgreSQL
        - port: 6379   # Redis
        - port: 443    # LLM provider HTTPS + AWS SM VPC endpoint
---
# Queue consumer: allow outbound only to RabbitMQ, Redis, RDS, LLM providers; no inbound
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: consumer-netpol
  namespace: llm-gateway
spec:
  podSelector:
    matchLabels:
      app: queue-consumer
  policyTypes:
    - Ingress
    - Egress
  ingress: []    # no inbound connections
  egress:
    - to: []
      ports:
        - port: 5672
        - port: 5432
        - port: 6379
        - port: 443
```

---

## 6. Health Probes

All services implement three probe types. The `/v1/health` response drives both liveness and readiness decisions.

| Service | Liveness path | Readiness path | Startup grace |
|---|---|---|---|
| `gateway` | `GET /v1/health` | `GET /v1/health` | 60s (12 × 5s) |
| `config-api` | `GET /v1/health` | `GET /v1/health` | 30s |
| `analytics-api` | `GET /health` | `GET /health` | 30s |
| `queue-consumer` | `exec: python -c sys.exit(0)` | same | 30s |
| `propagation-worker` | `exec: python -c sys.exit(0)` | same | 20s |

### Health check response interpretation

| Gateway `/v1/health` status | Liveness action | Readiness action |
|---|---|---|
| `200 healthy` | Pod kept alive | Pod receives traffic |
| `200 degraded` | Pod kept alive | Pod receives traffic (degraded tolerated) |
| `503 unhealthy` | Pod restarted after 3 failures | Pod removed from load balancer immediately |

### Graceful shutdown sequence

On `SIGTERM`, the gateway pod:
1. Sets readiness probe to fail immediately → removed from ALB target group within one health-check cycle (15s).
2. Continues processing in-flight requests.
3. After `terminationGracePeriodSeconds: 30`, `SIGKILL` is sent by Kubernetes.
4. In-flight queued jobs that were being processed by a consumer are re-queued by RabbitMQ after the AMQP connection drops (message was not acked).

---

## 7. Failure Isolation Domains

```
┌─────────────────────────────────────────────────────────────────────┐
│ Failure Domain: AZ-A node failure                                   │
│                                                                     │
│ Impact:  1 of 3 gateway pods lost                                   │
│          1 of 3 consumer pods lost                                  │
│          RabbitMQ node 1 lost (quorum maintained: 2 of 3 remain)    │
│          Redis: automatic failover to AZ-B replica (< 30s)          │
│          RDS: no impact (standby in AZ-B)                           │
│                                                                     │
│ Recovery: HPA schedules replacement gateway pod on AZ-B or AZ-C    │
│           KEDA schedules replacement consumer on AZ-B or AZ-C      │
│           ALB health checks route around failed pod within 45s      │
│                                                                     │
│ SLA impact: < 5% capacity reduction; availability maintained        │
└─────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────┐
│ Failure Domain: RDS primary failure (AZ-A)                          │
│                                                                     │
│ Impact:  PostgreSQL writes unavailable during failover              │
│          Failover duration: < 60s (RDS Multi-AZ automatic)          │
│          During failover: new requests served from Redis cache       │
│                           queue processing continues unaffected     │
│                           read-only analytics queries: degraded     │
│                                                                     │
│ Recovery: RDS promotes AZ-B standby to primary automatically       │
│           Gateway health: status="degraded" during failover         │
│           Full recovery: < 60s                                      │
└─────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────┐
│ Failure Domain: All pods on a single node crash                     │
│                                                                     │
│ Prevention: podAntiAffinity requiredDuring → max 1 gateway pod      │
│             per node; topologySpreadConstraints enforce AZ spread   │
│                                                                     │
│ Impact:  At most 1 gateway pod and 1 consumer pod affected          │
│          PodDisruptionBudget guarantees 2 gateway pods remain       │
│          PodDisruptionBudget guarantees 1 consumer pod remains      │
│                                                                     │
│ Recovery: Kubernetes reschedules pods on healthy nodes; < 2 minutes │
└─────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────┐
│ Failure Domain: LLM Provider outage                                 │
│                                                                     │
│ Impact:  Primary provider unavailable                               │
│                                                                     │
│ Recovery: Circuit breaker opens after 5 failures                    │
│           Failover chain routes to level-1/2/3 provider            │
│           No client-visible errors for single-provider failure      │
│           Circuit breaker auto-recovers after cooldown              │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 8. Node Group Configuration

| Node Group | Instance type | Count | AZ spread | Workloads |
|---|---|---|---|---|
| `gateway-ng` | `m6i.2xlarge` (8 vCPU, 32 GB) | 3 (1 per AZ) | Required | `gateway`, `config-api`, `analytics-api` |
| `worker-ng` | `m6i.xlarge` (4 vCPU, 16 GB) | 3 (1 per AZ) | Required | `queue-consumer`, `propagation-worker`, `health-check-worker` |
| `infra-ng` | `m6i.large` (2 vCPU, 8 GB) | 3 (1 per AZ) | Required | `rabbitmq` nodes, `qdrant`, `otel-collector` |

### Node labels and taints

```yaml
# gateway-ng nodes
labels:
  role: gateway
taints:
  - key: role
    value: gateway
    effect: NoSchedule

# worker-ng nodes
labels:
  role: worker

# infra-ng nodes
labels:
  role: infra
taints:
  - key: role
    value: infra
    effect: NoSchedule
```

### Tolerations in gateway Deployment

```yaml
tolerations:
  - key: role
    operator: Equal
    value: gateway
    effect: NoSchedule
nodeSelector:
  role: gateway
```

---

## 9. Resource Summary Table

| Workload | Replicas (min/max) | CPU request | CPU limit | Mem request | Mem limit | Scaling trigger |
|---|---|---|---|---|---|---|
| `gateway` | 3 / 20 | 500m | 2000m | 512Mi | 1Gi | CPU > 60% |
| `config-api` | 2 / 2 | 250m | 1000m | 256Mi | 512Mi | Fixed |
| `analytics-api` | 2 / 2 | 500m | 2000m | 512Mi | 2Gi | Fixed |
| `queue-consumer` | 2 / 30 | 250m | 1000m | 256Mi | 512Mi | RabbitMQ queue depth |
| `propagation-worker` | 1 / 1 | 100m | 500m | 128Mi | 256Mi | Fixed |
| `health-check-worker` | 1 / 1 | 100m | 500m | 128Mi | 256Mi | Fixed |
| `rabbitmq` (per node) | 3 / 3 | 500m | 2000m | 1Gi | 2Gi | Fixed (quorum) |
| `qdrant` | 1 / 1 | 500m | 2000m | 1Gi | 4Gi | Fixed |
| `otel-collector` | 1 / 1 | 250m | 1000m | 256Mi | 512Mi | Fixed |
