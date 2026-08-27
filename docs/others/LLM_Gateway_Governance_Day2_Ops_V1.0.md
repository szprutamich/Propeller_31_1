# LLM Gateway — Governance & Day-2 Operations Package

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §10  
**Implements Plan C artifact:** C3  
**Trigger condition:** Team confirmed; Sprint 7+

---

## Table of Contents

1. [RACI Table](#1-raci-table)
2. [Meeting Cadence](#2-meeting-cadence)
3. [Change Control Process](#3-change-control-process)
4. [Incident Response Model](#4-incident-response-model)
5. [Runbooks](#5-runbooks)
6. [On-Call Model](#6-on-call-model)
7. [Patch Cadence](#7-patch-cadence)
8. [Backup and Restore](#8-backup-and-restore)

---

## 1. RACI Table

**Roles:**  
- **PL** — Platform Lead  
- **PE** — Platform Engineer  
- **SA** — Security Architect  
- **DL** — DevOps Lead  
- **PO** — Product Owner  
- **QL** — QA Lead  

| Activity | PL | PE | SA | DL | PO | QL |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| Architecture decision (ADR) | A | C | C | C | I | I |
| API contract change | A | R | C | I | C | R |
| Security control change | A | C | R | C | I | I |
| Routing config change (PUT /v1/routing) | I | R | C | I | A | I |
| Model enable/disable | I | R | I | I | A | I |
| User tier change | I | R | I | I | A | I |
| API key rotation/revocation | I | R | R | I | A | I |
| Dependency upgrade (non-security) | C | R | I | R | I | A |
| Dependency upgrade (security patch) | A | R | R | R | I | C |
| K8s node group scaling | I | C | I | R | A | I |
| Incident declaration (Sev-1) | A | C | C | R | I | C |
| Incident declaration (Sev-2/3) | C | R | C | R | I | C |
| Post-mortem authoring | A | R | C | R | I | C |
| SLO review | A | R | C | R | C | C |
| Performance validation run | A | C | I | R | I | R |
| Phase 5 submission approval | A | C | C | C | R | R |
| On-call roster management | A | I | I | R | I | I |
| Backup/restore drill | I | C | I | R | I | A |

**Key:** R=Responsible, A=Accountable, C=Consulted, I=Informed

---

## 2. Meeting Cadence

### 2.1 Weekly steering meeting (RFP §10.1)

| Field | Value |
|---|---|
| Frequency | Every Monday, 10:00–10:30 UTC |
| Chair | Platform Lead |
| Attendees | PL, PE, SA, DL, PO, QL |
| Agenda | (1) SLO burn rate review; (2) open incidents / post-mortems; (3) upcoming changes; (4) blockers |
| Output | Meeting notes committed to `docs/governance/steering/YYYY-MM-DD.md` |

### 2.2 Weekly architecture checkpoint (RFP §10.1)

| Field | Value |
|---|---|
| Frequency | Every Wednesday, 14:00–14:45 UTC |
| Chair | Platform Lead (rotating) |
| Attendees | PL, PE, SA, DL |
| Agenda | (1) ADR review / new decisions; (2) API/data contract changes; (3) security review items; (4) tech debt backlog |
| Output | ADR updates committed; action items in issue tracker |

### 2.3 Monthly SLO report

| Field | Value |
|---|---|
| Frequency | First working day of each month |
| Owner | Platform Lead |
| Contents | Error budget consumption per SLO, top error contributors, trend, improvement actions for next month |
| Distribution | PL, PE, SA, DL, PO, QL + stakeholders |
| Committed to | `docs/governance/slo-reports/YYYY-MM.md` |

---

## 3. Change Control Process

### 3.1 Change categories

| Category | Examples | Approval required | Rollback window |
|---|---|---|---|
| **Standard** | Routing threshold tweak, model NFR score update, user tier change | PO sign-off only | 30 minutes (automatic via config rollback) |
| **Normal** | New model onboarding, dependency upgrade, K8s resource limit change | PL + PE review; PO approval | 1 hour |
| **Major** | New provider integration, data schema migration, security control change | PL + SA + PO approval; QA sign-off | 24 hours |
| **Emergency** | Security patch for Critical/High CVE, production incident mitigation | PL verbal approval; retrospective RFC within 24h | Immediate rollback if degradation detected |

### 3.2 RFC process (Normal and Major changes)

```
1. Engineer opens RFC in issue tracker using RFC template (below)
2. RFC assigned to reviewer(s) per RACI
3. Review period: 2 business days (Normal) / 5 business days (Major)
4. Approval: thumbs-up from all required approvers in issue tracker
5. Change scheduled in maintenance window calendar
6. Change executed with rollback criteria pre-defined
7. Post-change health check: all SLOs green for 30 minutes before RFC closed
8. RFC committed to docs/governance/rfcs/YYYY-RFC-NNN.md
```

### 3.3 RFC template

```markdown
## RFC-NNN: {Title}

**Date:** YYYY-MM-DD  
**Author:** {name}  
**Category:** Standard | Normal | Major | Emergency  
**Target date:** YYYY-MM-DD  

### Summary
{One paragraph describing the change}

### Motivation
{Why is this change needed?}

### Detailed design
{What exactly will change? Include config diffs, migration steps, deployment order}

### Rollback plan
{Exact steps to revert; expected rollback time; rollback trigger criteria}

### SLO impact
{Which SLOs may be affected during the change window? Expected degradation window?}

### Approvals
- [ ] Platform Lead
- [ ] Security Architect (if security-relevant)
- [ ] Product Owner
- [ ] QA Lead (if user-facing)
```

### 3.4 Rollback criteria (automatic triggers)

Any of the following automatically triggers a rollback of the most recent config change:
- Error rate exceeds 0.5% for > 2 consecutive minutes
- Cached latency P95 exceeds 1,000ms for > 2 consecutive minutes
- System availability drops below 99.9% for > 1 minute
- `ConfigStalenessExceeded` alarm fires (propagation > 30s)

Automatic rollback is executed by: `POST /v1/routing/rollback?to_version=N-1`

---

## 4. Incident Response Model

### 4.1 Severity definitions

| Severity | Definition | Response time | Resolution target |
|---|---|---|---|
| **Sev-1** | Complete service outage OR SLO-08 availability < 99.9% OR data breach suspected | Page immediately; bridge open within 5 min | < 1 hour |
| **Sev-2** | Partial degradation; single SLO breach; elevated error rate 0.1–1% | Notify on-call within 15 min | < 4 hours |
| **Sev-3** | Non-critical degradation; single component slow; no user impact | Notify team channel within 1 hour | < 24 hours |
| **Advisory** | SLO burn rate advisory; no active breach | Next business day | Next sprint |

### 4.2 Incident lifecycle

```
Detection
  └─► Alert fires in AlertManager → routed to PagerDuty → on-call paged
          │
          ▼
Triage (< 5 min for Sev-1)
  └─► On-call acknowledges page
      On-call opens incident bridge (Slack #incident-{YYYY-MM-DD-NNN})
      On-call performs initial triage (health endpoint, Grafana golden signals)
          │
          ▼
Mitigation
  └─► Apply immediate mitigation (rollback, circuit breaker, scale-out)
      Notify PL if Sev-1
      Update incident channel every 15 minutes
          │
          ▼
Resolution
  └─► All SLOs green for 30 consecutive minutes
      Incident declared resolved
      Incident record created in issue tracker
          │
          ▼
Post-mortem (mandatory for Sev-1/2)
  └─► Draft due within 48 hours of resolution
      Blameless; 5-whys root cause analysis
      Action items with owners and due dates
      Post-mortem published to docs/governance/post-mortems/
```

### 4.3 Escalation path

| Condition | Escalate to |
|---|---|
| Sev-1 not mitigated within 30 min | Platform Lead (24/7) |
| Sev-1 not resolved within 1 hour | Platform Lead + stakeholders notified |
| Data breach suspected | Security Architect + Legal immediately |
| Provider outage (all failover levels exhausted) | Notify affected users; post status page update |

---

## 5. Runbooks

Each runbook is committed to `docs/governance/runbooks/`. Links are embedded in AlertManager annotations.

### Runbook: High Error Rate (SLO-09)

```
Trigger: gateway_error_rate > 0.1% for 5 minutes

Steps:
1. Check GET /v1/health → identify which subsystem is degraded
2. Check Grafana: is error rate correlated with a recent deployment or config change?
   → Yes: rollback via POST /v1/routing/rollback or kubectl rollout undo
3. Check provider health: are all providers returning errors?
   → Yes: check provider status pages; activate next failover level manually if needed
4. Check RabbitMQ Management UI: is queue depth growing unboundedly?
   → Yes: scale consumers manually: kubectl scale deployment/queue-consumer --replicas=N
5. Check PostgreSQL: is RDS experiencing failover?
   → Yes: wait for RDS auto-failover (< 60s); monitor CloudWatch RDS metrics
6. If root cause not identified within 15 minutes: declare Sev-1; escalate to PL
```

### Runbook: Config Propagation Lag (SLO-11)

```
Trigger: propagation_lag_seconds > 25 (warning) or > 30 (Sev-1)

Steps:
1. Check propagation worker pod: kubectl get pod -l app=propagation-worker -n llm-gateway
   → If not Running: kubectl describe pod → check OOMKilled / CrashLoopBackOff
2. Restart if crashed: kubectl rollout restart deployment/propagation-worker -n llm-gateway
3. Check Redis connectivity: exec into worker pod; redis-cli ping
   → If Redis unreachable: check ElastiCache status in AWS Console
4. Force immediate refresh: kubectl exec -it {propagation-worker-pod} -- python -c "from worker import refresh_all_config; import asyncio; asyncio.run(refresh_all_config())"
5. Verify fix: watch prometheus metric propagation_lag_seconds → should drop to < 5s within 30s
```

### Runbook: RabbitMQ Queue Depth Growing (SLA-07 breach)

```
Trigger: rabbitmq_queue_messages{queue=~"llm.queue.*"} > 500 and not draining

Steps:
1. Check consumer pod count: kubectl get pod -l app=queue-consumer -n llm-gateway
2. Check KEDA ScaledObject status: kubectl describe scaledobject/queue-consumer-scaler -n llm-gateway
   → If KEDA not scaling: check TriggerAuthentication; check RabbitMQ exporter metrics
3. Manually scale consumers if KEDA is lagging: kubectl scale deployment/queue-consumer --replicas=10
4. Check for dead-letter accumulation: RabbitMQ Management UI → check DLQ depth
   → If DLQ growing: investigate consumer crash logs; fix root cause before replaying DLQ
5. Monitor queue drain rate; ensure depth returning to < 100 within 5 minutes of scale-out
```

### Runbook: Provider All-Levels Failover Exhausted (SLA-08)

```
Trigger: gateway_requests_total{status="502"} rate rising; all failover levels returning errors

Steps:
1. Check GET /v1/health → identify which providers are unhealthy
2. Check provider status pages (openai.com/status, status.anthropic.com, etc.)
3. If single provider outage: confirm circuit breaker is open; routing should avoid it automatically
4. If multiple providers down simultaneously:
   a. Consider reducing provider timeout: PUT /v1/routing with reduced ttl to fail faster
   b. Consider activating a backup provider not in current chain via PUT /v1/models
5. Post status page update: "LLM providers experiencing elevated errors; team investigating"
6. Notify affected users if outage > 15 minutes
7. Once providers recover: confirm circuit breaker closes (half-open → canary → closed)
```

### Runbook: RDS Failover (availability impact)

```
Trigger: CloudWatch RDS FreeStorageSpace alarm OR RDS failover event

Steps:
1. RDS Multi-AZ auto-failover initiates automatically (< 60s)
2. During failover: gateway serves from Redis cache; new requests may see elevated latency
3. Monitor: aws rds describe-events --source-identifier {db-identifier}
4. After failover: verify gateway health endpoint shows database: healthy
5. If failover does not complete within 90s: contact AWS Support
6. Post-failover: update connection pool max_connections if needed
7. Schedule post-mortem if failover was caused by resource exhaustion
```

### Runbook: Redis Cluster Unavailable

```
Trigger: RedisUnavailable CloudWatch alarm OR gateway health endpoint shows redis: unhealthy

Steps:
1. Check ElastiCache cluster status in AWS Console:
   aws elasticache describe-replication-groups --replication-group-id {cluster-id}
   → If failover in progress: wait up to 30s for replica promotion
2. Check gateway behaviour during outage:
   - Auth falls back to PostgreSQL (slower but functional per B4 §6.1)
   - Rate limit enforcement uses in-process token bucket (approximate)
   - Cache hit rate drops to 0% (all requests forwarded to LLM)
   - Config reads fall back to PostgreSQL
3. If ElastiCache node is unhealthy and not auto-recovering:
   a. Force replica promotion: AWS Console → ElastiCache → Modify → Promote Replica
   b. Monitor: aws elasticache describe-events
4. If cluster is unreachable due to network issue:
   a. Check EKS node security groups: verify port 6379 open to llm-gateway namespace
   b. Check VPC route tables and NACL rules
5. After Redis recovers:
   a. Propagation worker auto-re-populates config keys on reconnect (within 30s)
   b. Verify: propagation_lag_seconds drops below 5 in Grafana
   c. Verify: gateway health endpoint shows redis: healthy
6. If outage > 5 minutes: declare Sev-1; notify PL
7. Schedule post-mortem to review Redis capacity and failover behaviour
```

### Runbook: Qdrant Unavailable

```
Trigger: gateway health endpoint shows vector_store: unhealthy OR cache lookup errors in logs

Steps:
1. Check Qdrant pod status:
   kubectl get pod -l app=qdrant -n llm-infra
   → If CrashLoopBackOff: kubectl logs {pod} --previous to diagnose
2. Check EBS volume health:
   kubectl describe pod {qdrant-pod} | grep -A5 Volumes
   aws ec2 describe-volumes --volume-ids {vol-id}
3. Restart Qdrant if pod is in bad state:
   kubectl rollout restart statefulset/qdrant -n llm-infra
4. Verify Qdrant collection integrity after restart:
   curl http://qdrant.llm-infra.svc.cluster.local:6333/collections/semantic_cache
   → Check: vectors_count matches expected range (> 0 if cache was warm)
5. Gateway behaviour during Qdrant outage:
   - Cache lookup treated as cache miss (all requests forwarded to LLM)
   - No data loss: Qdrant is a cache, not a system of record
   - Cost and latency increase until Qdrant recovers
6. If EBS volume is corrupted: restore from latest EBS snapshot (B3 §8 restore procedure)
   Expected RTO: < 1 hour
7. Notify on-call of cache cold-start: expect elevated LLM costs until cache warms (up to 24h)
```

### Runbook: TLS Certificate Expiry

```
Trigger: ACM certificate expiry CloudWatch alarm (fires 30 days before expiry)
         OR HTTPS requests returning certificate error

Steps (ACM-managed certificates — normal path):
1. ACM auto-renews certificates 60 days before expiry automatically
2. If auto-renewal has not occurred 30 days before expiry:
   aws acm describe-certificate --certificate-arn {arn} | grep Status
   → If Status=PENDING_VALIDATION: re-validate DNS ownership
   aws acm resend-validation-email OR add/verify CNAME in Route 53
3. Verify renewal after DNS validation:
   aws acm describe-certificate --certificate-arn {arn} | grep NotAfter

Steps (internal mTLS certificates via ACM PCA — service mesh):
1. Check service mesh certificate TTL:
   kubectl exec -n llm-gateway {gateway-pod} -- openssl s_client -connect {service}:443 2>/dev/null | openssl x509 -noout -dates
2. If leaf certificates expired (24h TTL): service mesh should auto-rotate
   → If auto-rotation failed: restart the cert manager / service mesh control plane pod
   kubectl rollout restart deployment/aws-app-mesh-controller -n appmesh-system
3. After rotation: verify mTLS handshake succeeds between gateway and downstream services
4. If manual rotation needed:
   aws acm-pca issue-certificate --certificate-authority-arn {pca-arn} ...
5. Rotate AWS SM JWT signing key if its certificate is approaching expiry:
   aws secretsmanager put-secret-value --name llm-gateway/prod/jwt/private-key --secret-string {new-pem}
   Wait 60s for External Secrets Operator to sync; verify new JWT tokens are accepted
6. File post-mortem if certificate expired in production (auto-renewal failure)
```

### Runbook: AWS Secrets Manager Rotation Failure

```
Trigger: AWS SM rotation Lambda error in CloudWatch Logs
         OR credential rejected by downstream service (auth error in gateway logs)

Steps:
1. Identify which secret failed rotation:
   aws secretsmanager list-secrets --filter Key=tag-key,Values=rotation-failed
   OR check CloudWatch Logs: /aws/lambda/{rotation-lambda-name} for ERROR entries
2. Check the rotation Lambda execution:
   aws lambda invoke --function-name {rotation-lambda} --payload {} /tmp/out.json
   cat /tmp/out.json
3. If rotation Lambda failed at step testSecret (new credential not accepted by service):
   a. Manually verify new credential works against the target service
   b. If not working: generate fresh credential at source (provider console / RDS)
   c. Update secret manually: aws secretsmanager put-secret-value --name {secret-name} --secret-string {new-value}
4. Force External Secrets Operator to resync:
   kubectl annotate externalsecret {secret-name} -n llm-gateway force-sync=$(date +%s) --overwrite
5. Verify pods received new credential:
   kubectl rollout restart deployment/gateway -n llm-gateway
   kubectl rollout status deployment/gateway -n llm-gateway
6. Verify gateway health: GET /v1/health → all subsystems healthy
7. Re-enable SM rotation schedule if it was disabled during investigation:
   aws secretsmanager rotate-secret --secret-id {secret-name}
8. File post-mortem; review rotation Lambda error handling
```

---

## 6. On-Call Model

### 6.1 On-call rotation

| Slot | Coverage | Rotation period |
|---|---|---|
| Primary on-call | 24/7 pager duty | 1 week per engineer |
| Secondary on-call (shadow) | Available for Sev-1 escalation | 1 week per engineer (offset from primary) |
| Platform Lead | Available for Sev-1 escalation always | — |

Rotation managed in PagerDuty. Schedule committed to `docs/governance/oncall/schedule.md`.

### 6.2 On-call handoff checklist

```
Outgoing on-call must verify before handoff:
  [ ] No open Sev-1 or Sev-2 incidents
  [ ] All SLOs green (Grafana SLO Overview dashboard)
  [ ] No pending RFC changes scheduled in next 24 hours (or incoming is briefed)
  [ ] Propagation worker healthy
  [ ] RabbitMQ cluster healthy (3 nodes running)
  [ ] AWS SM credential rotation jobs ran successfully this week
  [ ] PagerDuty schedule updated for incoming on-call
  [ ] Slack #on-call channel updated with handoff note
```

---

## 7. Patch Cadence

| Component | Patch cadence | Emergency patch |
|---|---|---|
| OS / AMI (EKS nodes) | Monthly (during maintenance window) | Within 24h for Critical CVE |
| Kubernetes | Quarterly minor upgrade; monthly patch | Within 48h for Critical CVE |
| Application dependencies (pip/npm) | Weekly (Dependabot PRs reviewed and merged) | Same day for Critical/High CVE |
| Container base images | On every build (latest digest pinned weekly) | Rebuild immediately on Critical CVE |
| AWS RDS PostgreSQL | Minor: quarterly; Major: annual with migration plan | AWS-managed for security patches |
| RabbitMQ | Quarterly (rolling upgrade via K8s Operator) | Within 48h for Critical CVE |
| Qdrant | Monthly | Within 48h for Critical CVE |

All patches follow the change control process (§3). Security patches use Emergency category.

### 7.1 Penetration Testing Schedule

| Test type | Frequency | Scope | Owner | Evidence |
|---|---|---|---|---|
| External penetration test | Annual (Q1) | Full platform: gateway API, Config UI, analytics API, AWS infrastructure | External security firm (vendor TBD) | Report committed to `docs/governance/security/pentest-YYYY.pdf` |
| Internal DAST scan | Quarterly | All API endpoints in staging environment | DevOps Lead using OWASP ZAP | Scan report in `docs/governance/security/dast-YYYY-QN.html` |
| Dependency vulnerability audit | Weekly (automated) | All pip and npm dependencies | CI/CD pipeline (`pip-audit`, `npm audit`) | CI job output; failures block merge |
| Container image scan | On every build | All produced container images | CI/CD pipeline (AWS ECR Trivy) | Scan report attached to each release artefact |
| Infrastructure security scan | Monthly | Terraform / Helm chart (IaC) | CI/CD pipeline (Checkov) | CI job output |
| AWS Security Hub findings review | Monthly | All AWS accounts in scope | DevOps Lead | Finding triage logged in `docs/governance/security/hub-review-YYYY-MM.md` |

**Penetration test acceptance criteria:**
- Zero Critical or High findings unmitigated at time of Phase 5 submission.
- All Medium findings have a documented accepted-risk entry or mitigation plan.
- Penetration test report dated within 12 months of Phase 5 submission date.

**Responsible disclosure policy:**  
Security researchers discovering vulnerabilities should report them to `security@{platform-domain}`. Reports are triaged within 2 business days. Researchers are credited in the release notes for confirmed vulnerabilities. CVE assignment requested for Critical and High findings.

---

## 8. Backup and Restore

### 8.1 Backup schedule

| Data store | Backup type | Frequency | Retention | Storage |
|---|---|---|---|---|
| RDS PostgreSQL | Automated snapshot | Daily | 30 days | AWS RDS automated backups (S3) |
| RDS PostgreSQL | Manual snapshot | Before every Major change | 90 days | AWS RDS manual snapshots |
| ElastiCache Redis | AOF persistence | Continuous | Rolling 24h | ElastiCache node storage |
| ElastiCache Redis | RDB snapshot | Every 6 hours | 7 days | S3 via ElastiCache backup |
| Qdrant vector data | Volume snapshot (EBS) | Daily | 14 days | AWS EBS snapshots |
| Audit logs (CloudWatch) | Continuous export | Real-time | 7 years (CloudWatch retention) | CloudWatch Logs |
| K8s config (Helm/Terraform) | Git repository | On every change | Indefinite | Git (source of truth) |

### 8.2 RTO / RPO targets

| Data store | RPO (max data loss) | RTO (max restore time) |
|---|---|---|
| RDS PostgreSQL (primary) | < 5 minutes (continuous backup) | < 60 seconds (Multi-AZ auto-failover) |
| RDS PostgreSQL (disaster recovery) | < 24 hours (daily snapshot) | < 2 hours (snapshot restore) |
| ElastiCache Redis | < 6 hours (RDB snapshot) | < 30 minutes (cluster recreation) |
| Qdrant | < 24 hours (daily EBS snapshot) | < 1 hour (volume restore + re-index) |

### 8.3 Restore drill schedule

| Drill | Frequency | Owner | Evidence |
|---|---|---|---|
| RDS point-in-time restore | Quarterly | DevOps Lead | Restore to isolated test environment; verify data integrity; record RTO |
| Redis cluster recreation from RDB | Quarterly | DevOps Lead | Recreate Redis in test namespace; verify key counts and TTLs |
| Qdrant volume restore | Bi-annually | DevOps Lead | Restore from EBS snapshot; verify collection entry count |
| Full DR simulation (all stores) | Annually | Platform Lead | Simulate AZ failure; restore all stores; verify gateway health |

Drill results committed to `docs/governance/dr-drills/YYYY-QN.md`.
