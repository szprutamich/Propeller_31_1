# Disaster Recovery Plan (DRP)

## Overview

This document defines the Disaster Recovery Plan (DRP) for the **my-monorepo** project — a full-stack monorepo consisting of:

- **`apps/ui`** — Vite-based JavaScript frontend
- **`apps/server`** — Python FastAPI backend
- **Database** — PostgreSQL (managed via SQLAlchemy + Alembic)

The goal of this plan is to ensure the system can recover from unexpected failures, data loss, or infrastructure outages with minimal downtime and data loss.

---

## Key Metrics

| Metric | Definition | Target |
|---|---|---|
| **RTO** (Recovery Time Objective) | Maximum acceptable downtime | **≤ 1 hour** |
| **RPO** (Recovery Point Objective) | Maximum acceptable data loss window | **≤ 15 minutes** |
| **MTTR** (Mean Time To Recover) | Average time to restore service | **≤ 30 minutes** |

---

## Disaster Scenarios & Severity Levels

| Level | Severity | Examples |
|---|---|---|
| P1 | Critical | Full production outage, database corruption, data breach |
| P2 | High | API service down, failed deployment, partial data loss |
| P3 | Medium | Degraded performance, single service failure, CDN outage |
| P4 | Low | Non-critical feature failure, staging environment down |

---

## System Component Map

```mermaid
flowchart TD
    Users -->|HTTPS| CDN[CDN / Static Hosting]
    CDN --> UI[Frontend - Vite UI]
    UI -->|API calls| LB[Load Balancer]
    LB --> API1[FastAPI Server - Instance 1]
    LB --> API2[FastAPI Server - Instance 2]
    API1 --> DB[(PostgreSQL Primary)]
    API2 --> DB
    DB --> DBR[(PostgreSQL Replica)]
    DB --> S3[Backup Storage - S3]
```

---

## Backup Strategy

### Database (PostgreSQL)

| Backup Type | Frequency | Retention | Storage |
|---|---|---|---|
| Continuous WAL archiving | Real-time | 7 days | S3 / Cloud Storage |
| Full snapshot | Daily (02:00 UTC) | 30 days | S3 / Cloud Storage |
| Weekly snapshot | Weekly (Sunday) | 12 weeks | S3 / Cloud Storage |
| Monthly snapshot | Monthly | 12 months | S3 / Cloud Storage |

- Backups are **encrypted at rest** using AES-256
- Backups are stored in a **separate region** from primary infrastructure
- Backup restoration is **tested monthly** in an isolated environment

### Application & Configuration

| Asset | Backup Method | Location |
|---|---|---|
| Source code | Git repository | GitHub (mirrored) |
| Docker images | Tagged & pushed on every release | Container Registry |
| Environment configs | Encrypted secrets | GitHub Secrets / Vault |
| Alembic migrations | Version-controlled in repo | Git |
| Infrastructure definitions | Infrastructure-as-Code (IaC) | Git |

---

## Disaster Recovery Procedures

### Scenario 1 — Full Production Outage (P1)

**Symptoms:** All services unreachable, health checks failing across all instances.

```mermaid
flowchart TD
    A[Alert Triggered] --> B[On-call Engineer Notified]
    B --> C[Declare Incident - P1]
    C --> D{Root Cause?}
    D -->|Infrastructure| E[Failover to DR Region]
    D -->|Bad Deployment| F[Rollback to Last Good Image]
    D -->|Database| G[Promote Read Replica]
    E --> H[Verify Health Checks]
    F --> H
    G --> H
    H -->|Pass| I[Restore Traffic]
    H -->|Fail| J[Escalate to Engineering Lead]
    I --> K[Post-Incident Review]
```

**Steps:**
1. On-call engineer acknowledges alert within **5 minutes**
2. Check status dashboard and logs for root cause
3. If infrastructure failure → trigger **regional failover**
4. If bad deployment → run **rollback pipeline** (see Rollback section)
5. If database issue → **promote read replica** to primary
6. Verify all health check endpoints return `200 OK`
7. Gradually restore traffic via load balancer
8. Notify stakeholders of resolution
9. Schedule post-incident review within 48 hours

**Target RTO:** ≤ 1 hour

---

### Scenario 2 — Database Failure / Corruption (P1)

**Symptoms:** API returns 500 errors related to DB, data inconsistencies detected.

**Steps:**
1. Immediately **set API to read-only mode** (if supported) to prevent further writes
2. Identify the point of corruption using PostgreSQL logs
3. If replica is healthy → **promote replica to primary**:
   ```bash
   # On replica server
   pg_ctl promote -D /var/lib/postgresql/data
   ```
4. If replica is also affected → **restore from last known good backup**:
   ```bash
   # Restore from S3 snapshot
   aws s3 cp s3://backups/postgres/latest.dump /tmp/restore.dump
   pg_restore -U postgres -d mydb /tmp/restore.dump
   ```
5. Run Alembic migrations to verify schema integrity:
   ```bash
   alembic upgrade head
   ```
6. Re-enable write access and verify data integrity
7. Update DNS / connection strings if primary endpoint changed

**Target RPO:** ≤ 15 minutes (WAL replay from last archive)

---

### Scenario 3 — Failed Deployment / Bad Release (P2)

**Symptoms:** Spike in error rates, health checks failing after a new deployment.

**Steps:**
1. Detect via automated health check failure post-deployment
2. Trigger **automatic or manual rollback** in CI/CD pipeline:
   ```bash
   # Roll back to the previous Docker image tag
   docker pull registry/server:previous-stable-tag
   docker stop server && docker run -d registry/server:previous-stable-tag
   ```
3. If DB migration was part of the release, run:
   ```bash
   alembic downgrade -1
   ```
4. Verify system is stable with previous version
5. Investigate root cause before re-attempting deployment

**Target RTO:** ≤ 15 minutes

---

### Scenario 4 — Frontend / CDN Outage (P3)

**Symptoms:** UI unreachable, CDN returning errors.

**Steps:**
1. Check CDN provider status page
2. If CDN is down → **switch DNS to backup CDN or secondary origin**
3. Re-deploy static assets from last known good build artifact:
   ```bash
   aws s3 sync apps/ui/dist/ s3://my-bucket/ui/ --delete
   aws cloudfront create-invalidation --distribution-id XXXXX --paths "/*"
   ```
4. Verify UI loads correctly from backup origin
5. Monitor until primary CDN is restored, then switch back

**Target RTO:** ≤ 20 minutes

---

### Scenario 5 — Security Breach / Data Exposure (P1)

**Symptoms:** Unauthorized access detected, suspicious activity in logs, potential data exfiltration.

**Steps:**
1. **Immediately isolate** affected systems (remove from load balancer)
2. Revoke all active JWT tokens by rotating the JWT secret key
3. Rotate all database credentials and API secrets:
   ```bash
   # Update secrets in Vault / GitHub Secrets
   # Redeploy services with new credentials
   ```
4. Preserve logs and evidence (do NOT wipe systems before forensics)
5. Notify security team and legal/compliance within **1 hour**
6. Notify affected users per regulatory requirements (GDPR, etc.) within **72 hours**
7. Conduct full security audit before restoring public access
8. Apply patches and harden the entry point that was exploited

---

## Regional Failover

The system maintains a **hot standby** in a secondary cloud region:

| Component | Primary Region | DR Region | Failover Method |
|---|---|---|---|
| FastAPI Backend | Region A | Region B | DNS failover / Load Balancer |
| PostgreSQL DB | Region A | Region B | Replica promotion |
| Static UI Assets | CDN (global) | S3 origin fallback | DNS switch |
| Container Registry | Region A | Mirrored to Region B | Pull from mirror |

**Failover DNS TTL:** Set to **60 seconds** to allow rapid switching.

---

## Rollback Strategy

### Application Rollback

Every production deployment tags the Docker image with:
- The Git commit SHA
- A `stable` floating tag pointing to the last known good image

```bash
# Rollback server to last stable image
docker pull registry/server:stable
docker stop server
docker run -d --name server registry/server:stable
```

### Database Rollback

- Alembic migrations are written to be **reversible**
- Each release documents which migration version it targets
- Rollback command:
  ```bash
  alembic downgrade <previous_revision_id>
  ```

### Frontend Rollback

- Previous `dist/` build artifacts are retained in S3 for **30 days**
- Roll back by re-syncing a previous artifact version to the CDN

---

## Monitoring & Alerting

| Check | Tool | Frequency | Alert Channel |
|---|---|---|---|
| API health endpoint (`/health`) | Uptime monitor | Every 30s | PagerDuty + Slack |
| Database connectivity | App-level check | Every 60s | PagerDuty |
| Error rate spike (>1%) | APM / Datadog | Real-time | PagerDuty + Slack |
| CPU / Memory > 85% | Cloud monitoring | Real-time | Slack |
| Disk space > 80% | Cloud monitoring | Real-time | Slack |
| Backup job failure | Backup monitor | Daily | Email + Slack |
| SSL certificate expiry | Certificate monitor | Daily (30d warning) | Email |

---

## Incident Response Contacts

| Role | Responsibility | Escalation Time |
|---|---|---|
| On-call Engineer | First responder, initial triage | Immediate |
| Engineering Lead | Technical decision-making | +15 min if unresolved |
| DevOps / Infra Lead | Infrastructure & failover | +15 min if unresolved |
| Product Manager | Stakeholder communication | +30 min for P1/P2 |
| Security Lead | Security incidents | Immediate for P1 breach |

---

## Recovery Testing Schedule

| Test Type | Frequency | Description |
|---|---|---|
| Backup restoration test | Monthly | Restore DB snapshot to isolated environment |
| Failover drill | Quarterly | Simulate regional failover end-to-end |
| Rollback drill | Per release cycle | Test rollback of latest deployment |
| Chaos engineering | Quarterly | Inject failures to test resilience |
| Full DR simulation | Annually | Full end-to-end disaster scenario |

---

## Post-Incident Review (PIR) Template

After every P1/P2 incident, complete a PIR within **48 hours**:

1. **Incident summary** — What happened and when?
2. **Timeline** — Chronological sequence of events
3. **Root cause** — Technical and process root causes
4. **Impact** — Users affected, data lost, downtime duration
5. **Resolution** — What fixed the issue?
6. **Action items** — What changes are being made to prevent recurrence?
7. **Lessons learned** — What did the team learn?

---

## Document Maintenance

| Item | Detail |
|---|---|
| Owner | Engineering / DevOps Team |
| Review Frequency | Every 6 months or after any P1 incident |
| Last Reviewed | _(update on each review)_ |
| Version | 1.0 |
