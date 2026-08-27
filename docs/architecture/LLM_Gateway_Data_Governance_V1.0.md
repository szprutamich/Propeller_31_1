# LLM Gateway — Data Governance Package

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §12  
**Implements Plan C artifact:** C4  
**Trigger condition:** Legal/compliance stakeholder available; Sprint 6+

> This document formalises all data governance obligations for the LLM Gateway Platform.  
> It builds on the retention policy defined in `LLM_Gateway_Data_Contracts_V1.0.md` §9  
> and the audit log schema in `LLM_Gateway_Security_Annex_V1.0.md` §8.

---

## Table of Contents

1. [Data Classification](#1-data-classification)
2. [Retention Matrix](#2-retention-matrix)
3. [Prompt Redaction Policy](#3-prompt-redaction-policy)
4. [Controlled Access to Cached Content](#4-controlled-access-to-cached-content)
5. [Deletion and Right-to-Remove Workflow](#5-deletion-and-right-to-remove-workflow)
6. [Sensitive Data Access Auditability](#6-sensitive-data-access-auditability)
7. [Anomaly Detection on Data Access](#7-anomaly-detection-on-data-access)
8. [Legal Hold Process](#8-legal-hold-process)
9. [Data Subject Rights](#9-data-subject-rights)
10. [Governance Roles and Contacts](#10-governance-roles-and-contacts)

---

## 1. Data Classification

| Class | Label | Examples | Sensitivity |
|---|---|---|---|
| DC-A | **Operational metadata** | Request timestamps, token counts, latency, cost, model used, cache hit flag | Internal |
| DC-B | **Identity data** | User display name, contact email (hashed in logs), API key prefix | Confidential |
| DC-C | **Prompt content** | Raw text of `messages[].content` submitted by clients | **Restricted** |
| DC-D | **Completion content** | LLM response text stored in semantic cache (`response_payload`) | **Restricted** |
| DC-E | **Audit records** | Operator identity, action, before/after values, timestamps | Confidential |
| DC-F | **Credentials** | API key hashes, JWT signing keys (in AWS SM only) | **Restricted** |
| DC-G | **Analytics aggregates** | KPI totals, model distributions, cost summaries (no individual data) | Internal |

---

## 2. Retention Matrix

| Data contract | Class | Hot retention | Archive | Delete | Legal hold |
|---|---|---|---|---|---|
| DC-001 Per-request record | DC-A, DC-B | 90 days (PostgreSQL partitioned) | 90d–2yr (S3 Glacier) | After 2 years | Suspended on hold flag |
| DC-002 Model registry | DC-A | Indefinite (active); 1yr after soft-delete | — | After 1yr soft-delete | N/A |
| DC-003 User records | DC-B | Indefinite (active) | — | Anonymise after 2yr inactive | Suspended on hold flag |
| DC-004 Routing config | DC-A | All versions indefinitely | — | Never (audit lineage) | N/A |
| DC-005 Audit log | DC-E | 7 years (PostgreSQL) | After 2yr → S3 Glacier | After 7 years | Suspended on hold flag |
| DC-006 Semantic cache | DC-C, DC-D | 7-day TTL (Qdrant auto-expiry) | — | Auto-expired by TTL | N/A (short TTL makes hold impractical) |
| DC-007 Operational state | DC-A | Redis TTL per key | — | Auto-expired | N/A |
| CloudWatch access logs | DC-A | 90 days | — | After 90 days | Suspended on hold flag |
| CloudWatch audit logs | DC-E | 7 years | — | After 7 years | Suspended on hold flag |

---

## 3. Prompt Redaction Policy

**RFP reference:** §5.5 Data Privacy, §12.2  
**Owner:** Security Architect + Legal  
**Status:** Active — policy below is the agreed baseline pending legal review

### 3.1 Operational log pipeline (CloudWatch)

Prompt content (DC-C) and completion content (DC-D) are **never written to operational logs**.

The following fields are explicitly prohibited in all log entries (enforced by the structured log schema in `LLM_Gateway_Security_Annex_V1.0.md` §8):

| Prohibited field | Reason |
|---|---|
| `messages[].content` (prompt text) | Restricted class DC-C |
| `choices[].message.content` (completion text) | Restricted class DC-D |
| `response_payload` (cached response body) | Restricted class DC-D |
| Plaintext API keys | Never logged; only `api_key_prefix` |
| `contact_email` in plaintext | Logged as SHA-256 hash only |

**Enforcement:** The gateway log middleware applies field exclusion before any log emission. A unit test suite (`apps/server/test/unit/test_log_redaction.py`) asserts that no test request containing prompt content produces a log entry with that content.

### 3.2 OTel trace pipeline

OTel spans must not carry prompt or completion text as span attributes. Permitted attributes:

| Permitted | Prohibited |
|---|---|
| `prompt_tokens`, `completion_tokens` | `prompt_text`, `completion_text` |
| `model_used`, `provider_used` | `messages` array |
| `cache_hit`, `similarity_score` | `response_payload` |
| `user_id` (hashed), `tier` | `user_email`, `api_key` |

**Enforcement:** OTel SDK attribute allow-list configured in `otel_config.yaml`; validated by CI test.

### 3.3 Semantic cache storage

Prompt-derived embeddings (1536-dim vectors) and response payloads are stored in Qdrant (DC-006).

- Embeddings are mathematical representations; they do not directly expose prompt text.
- Response payloads (`response_payload`) are gzip-compressed and stored as binary; access is role-restricted (see §4).
- Qdrant is deployed in a private subnet with no public endpoint; access requires mTLS client certificate.

---

## 4. Controlled Access to Cached Content

**RFP reference:** §12.2  
**Owner:** Security Architect

### 4.1 Qdrant access control model

| Role | Permitted operations | Prohibited |
|---|---|---|
| `gateway` service account | `upsert`, `search`, `get` (for cache lookup and storage) | `delete_collection`, direct `response_payload` export |
| `admin` JWT role | `search`, `get` (for debug only, requires audit log entry) | `delete_collection` |
| `read-only` JWT role | `search` (metadata only — `response_payload` field masked) | `get` with payload, any write |
| `analytics` service account | `search` (metadata only — hit_count, cost_usd, similarity statistics) | Any access to `response_payload` |

### 4.2 Response payload masking

When the `read-only` role calls any Qdrant search or get operation through the gateway or analytics API, the `response_payload` field is replaced with `[REDACTED]` before the response is returned. Masking is enforced in the analytics API layer, not in Qdrant itself.

### 4.3 Audit requirement

Every `admin`-role access to Qdrant that retrieves `response_payload` must produce a DC-005 audit record with:
- `event_type: cache_content_accessed`
- `actor_user_id`, `actor_role`, `actor_ip`
- `resource_type: semantic_cache`
- `resource_id: {point_id}`
- `access_reason`: operator-supplied string (required)

---

## 5. Deletion and Right-to-Remove Workflow

**RFP reference:** §12.3  
**Owner:** Platform Lead + Security Architect

### 5.1 Scheduled retention-driven deletion

The `retention-cleanup` CronJob (runs nightly at 02:00 UTC) executes:

```
For each data class past its retention window:
  1. Write DC-005 audit record (event_type=data_deleted, resource_type, count_rows)
     BEFORE any deletion
  2. Execute deletion:
     - DC-001: DROP PARTITION for expired month partition
     - DC-003: Anonymise user row (null display_name, hash email, revoke key)
     - DC-005: Archive to S3 Glacier rows older than 2 years
  3. Emit Prometheus counter: gateway_data_deletions_total{data_class, reason=retention}
  4. Log completion to CloudWatch /llm-gateway/audit log group
```

### 5.2 User-initiated deletion (right-to-remove)

Triggered by operator via admin API or internal request ticket:

```
Step 1: Operator identifies user_id from display_name or contact_email
Step 2: Operator calls DELETE /v1/users/{user_id}  (admin role required)
  → Gateway executes:
    a. Immediately: SADD revoked_keys {api_key_hash} (prevent further requests)
    b. Immediately: Write DC-005 audit record (event_type=data_deleted, actor, user_id)
    c. Async (within 1 hour): 
       - Anonymise DC-003 user row: display_name="[DELETED]", contact_email=SHA256, deleted_at=now()
       - Null-out user_id + api_key_prefix in DC-001 request rows (preserves aggregate analytics)
       - Revoke all active API keys for this user
    d. Within 24 hours:
       - Remove any Qdrant cache entries uniquely attributable to this user
         (where api_key_prefix matches; rare — most cache entries are shared)
Step 3: Operator confirms completion: GET /v1/users/{user_id}/deletion-status
Step 4: Emit Prometheus counter: gateway_data_deletions_total{data_class=user, reason=right_to_remove}
Step 5: Send confirmation to requesting party (if applicable)
```

### 5.3 Deletion verification

After any deletion, the operator must verify:
```
SELECT COUNT(*) FROM requests WHERE user_id = '{deleted_user_id}' AND user_id IS NOT NULL;
-- Expected: 0 (all rows anonymised)

SELECT COUNT(*) FROM users WHERE user_id = '{deleted_user_id}' AND deleted_at IS NULL;
-- Expected: 0 (user soft-deleted)
```

---

## 6. Sensitive Data Access Auditability

**RFP reference:** §12.4  
**Owner:** Security Architect + DevOps Lead

### 6.1 Audit events that must be captured

All of the following produce DC-005 audit records (in addition to those defined in `LLM_Gateway_Security_Annex_V1.0.md` §8):

| Event type | Trigger |
|---|---|
| `cache_content_accessed` | Admin retrieves `response_payload` from Qdrant (§4.3) |
| `data_deleted` | Retention job or right-to-remove deletion of any DC class |
| `data_exported` | Any bulk export of DC-001 or DC-005 data (future export endpoint) |
| `user_anonymised` | Right-to-remove anonymisation of DC-003 user row |
| `legal_hold_applied` | Legal hold flag set on a user or data class |
| `legal_hold_released` | Legal hold flag removed |

### 6.2 Audit query examples

```sql
-- All data deletions in last 30 days
SELECT * FROM audit_log
WHERE event_type = 'data_deleted'
  AND timestamp >= now() - INTERVAL '30 days'
ORDER BY timestamp DESC;

-- All cache content accesses by admin users
SELECT actor_user_id, resource_id, change_reason, timestamp
FROM audit_log
WHERE event_type = 'cache_content_accessed'
ORDER BY timestamp DESC;

-- All right-to-remove events
SELECT * FROM audit_log
WHERE event_type IN ('data_deleted', 'user_anonymised')
  AND change_reason ILIKE '%right to remove%'
ORDER BY timestamp DESC;
```

---

## 7. Anomaly Detection on Data Access

**RFP reference:** §12.4  
**Owner:** DevOps Lead

### 7.1 CloudWatch anomaly detection rules

The following CloudWatch Metric Math anomaly detection alarms are configured on `/llm-gateway/audit` log group:

| Alarm | Metric | Threshold | Severity |
|---|---|---|---|
| `AuditCacheAccessSpike` | Count of `cache_content_accessed` events per hour | > 3× 7-day baseline | Sev-2 |
| `AuditDataDeletionSpike` | Count of `data_deleted` events per hour | > 5× 7-day baseline | Sev-2 |
| `AuditUnexpectedExport` | Count of `data_exported` events | Any occurrence | Sev-1 |
| `AuditLegalHoldChange` | Count of `legal_hold_applied` + `legal_hold_released` events | Any occurrence | Sev-1 (notify SA + Legal immediately) |

### 7.2 Anomaly investigation workflow

```
On AuditCacheAccessSpike or AuditDataDeletionSpike:
  1. Identify actor_user_id and actor_ip from audit_log
  2. Verify the actor is a known operator with a legitimate task
  3. If unknown actor: suspend account immediately; notify Security Architect
  4. File investigation report in docs/governance/security-investigations/

On AuditUnexpectedExport:
  1. Immediately notify Security Architect and Platform Lead
  2. Identify data volume and destination
  3. Determine if authorised (new export feature) or breach
  4. If breach: follow data breach response procedure (notify Legal within 1 hour)
```

---

## 8. Legal Hold Process

**RFP reference:** §12.1  
**Owner:** Platform Lead + Legal

### 8.1 Applying a legal hold

A legal hold suspends all retention-driven deletion for the affected data subject or data class.

```
Trigger: Legal team requests hold (email or ticket to Platform Lead)

Steps:
  1. Platform Lead sets legal_hold_flag=true for affected user_id in DC-003 users table
  2. Retention cleanup CronJob skips rows where legal_hold_flag=true
  3. Write DC-005 audit record (event_type=legal_hold_applied, actor, scope, reason)
  4. Confirm hold to Legal in writing
  5. Notify on-call that hold is active (to prevent accidental deletion)
```

### 8.2 Releasing a legal hold

```
Trigger: Legal team confirms hold can be released

Steps:
  1. Platform Lead clears legal_hold_flag=false in DC-003
  2. Write DC-005 audit record (event_type=legal_hold_released, actor, scope, reason)
  3. Data resumes normal retention schedule from the original deletion date
     (retention clock was paused, not reset)
  4. Confirm release to Legal in writing
```

### 8.3 Hold inventory

Active holds tracked in `docs/governance/legal-holds/active-holds.md` (restricted access — SA + Legal + PL only):

```markdown
## Active Legal Holds

| Hold ID | User/Scope | Applied date | Requested by | Legal matter | Review date |
|---|---|---|---|---|---|
| LH-001 | user_id=xxx | YYYY-MM-DD | Legal@example.com | Matter ref | YYYY-MM-DD |
```

---

## 9. Data Subject Rights

| Right | Supported | Implementation |
|---|---|---|
| Right to access (GDPR Art. 15) | ✅ | Operator exports DC-001 rows for user_id (de-identified of other users); provides on request within 30 days |
| Right to erasure (GDPR Art. 17) | ✅ | Right-to-remove workflow (§5.2); anonymisation within 24h |
| Right to restriction (GDPR Art. 18) | ✅ | Legal hold (§8) suspends deletion; API key revocation stops processing |
| Right to data portability (GDPR Art. 20) | ✅ | CSV export of DC-001 operational metadata for the user_id |
| Right to object (GDPR Art. 21) | ✅ | Operator disables account and stops all processing |
| Right not to be subject to automated decision (GDPR Art. 22) | ✅ | No automated decisions affecting individuals; routing is technical only |

---

## 10. Governance Roles and Contacts

| Role | Name / Contact | Responsibilities |
|---|---|---|
| Data Protection Officer (DPO) | TBD — Legal team | Overall GDPR compliance; data subject rights requests |
| Security Architect | TBD | Prompt redaction policy; cache access control; breach response |
| Platform Lead | TBD | Legal hold management; deletion workflow approval; governance reporting |
| DevOps Lead | TBD | Retention CronJob; anomaly detection alarms; CloudWatch log management |

> Contact details populated when team is confirmed (Sprint 7+). Placeholder until then.
