# LLM Gateway — Security & Privacy Annex

**Version:** 1.0  
**Date:** 2026-08-27  
**Status:** Proposed  
**Source of truth:** `RFP-LLM-Gateway-V3.md` §5.5, §12  
**Implements Plan A artifact:** A4  

> This document defines implementation-grade security controls for the LLM Gateway Platform.  
> Every control maps to a specific RFP obligation. Controls marked **[MANDATORY]** must be  
> satisfied before any phase gate sign-off.

---

## Table of Contents

1. [RBAC Matrix](#1-rbac-matrix)
2. [Authentication Controls](#2-authentication-controls)
3. [Encryption in Transit](#3-encryption-in-transit)
4. [Encryption at Rest](#4-encryption-at-rest)
5. [API Key Lifecycle](#5-api-key-lifecycle)
6. [AWS Secrets Manager Integration](#6-aws-secrets-manager-integration)
7. [Input Validation Standards](#7-input-validation-standards)
8. [Audit Logging Specification](#8-audit-logging-specification)
9. [CI/CD Security Gates](#9-cicd-security-gates)
10. [Vulnerability Baseline](#10-vulnerability-baseline)
11. [Security Control Traceability](#11-security-control-traceability)

---

## 1. RBAC Matrix

**RFP reference:** §5.5 — Role-based access control with at minimum three roles.  
**[MANDATORY]**

### Roles

| Role | Description | Assigned to |
|---|---|---|
| `user` | Gateway API access only — submit completions, poll queue status | API key holders (client applications) |
| `admin` | Full configuration, user management, and analytics read/write access | Platform operators, on-call engineers |
| `read-only` | Analytics and configuration read access; no write or management operations | Business analysts, engineering managers |

### Endpoint-level permission matrix

| Endpoint | `user` | `admin` | `read-only` | Auth mechanism |
|---|:---:|:---:|:---:|---|
| `POST /v1/chat/completions` | ✅ | ✅ | ❌ | API key |
| `GET /v1/queue/{id}/status` | ✅ (own jobs only) | ✅ | ❌ | API key |
| `GET /v1/health` | ✅ | ✅ | ✅ | None (public) |
| `GET /v1/cache/stats` | ❌ | ✅ | ✅ | JWT |
| `DELETE /v1/cache` | ❌ | ✅ | ❌ | JWT |
| `GET /v1/analytics/metrics` | ❌ | ✅ | ✅ | JWT |
| `POST /v1/analytics/chat` | ❌ | ✅ | ✅ | JWT |
| `GET /v1/models` | ❌ | ✅ | ✅ | JWT |
| `PUT /v1/models/{id}` | ❌ | ✅ | ❌ | JWT |
| `GET /v1/routing` | ❌ | ✅ | ✅ | JWT |
| `PUT /v1/routing` | ❌ | ✅ | ❌ | JWT |
| `GET /v1/users` | ❌ | ✅ | ❌ | JWT |
| `POST /v1/users` | ❌ | ✅ | ❌ | JWT |
| `PUT /v1/users/{id}/tier` | ❌ | ✅ | ❌ | JWT |
| `POST /v1/users/{id}/api-key/rotate` | ❌ | ✅ | ❌ | JWT |
| `DELETE /v1/users/{id}/api-key` | ❌ | ✅ | ❌ | JWT |
| `POST /v1/admin/simulate-failure` | ❌ | ✅ | ❌ | JWT |
| `DELETE /v1/admin/simulate-failure/{id}` | ❌ | ✅ | ❌ | JWT |

### Role assignment

- Roles are embedded as claims in the JWT issued by the Config UI authentication flow.
- JWT claim structure: `{ "sub": "{user_id}", "role": "admin", "exp": ..., "iat": ... }`
- Role changes take effect on the next JWT issuance (current tokens honour original role until expiry).
- JWT TTL: 8 hours for `admin`; 12 hours for `read-only`.
- Refresh tokens: not issued — re-authentication required after expiry.

---

## 2. Authentication Controls

**RFP reference:** §5.5 — API key authentication on all gateway endpoints; JWT for Config UI.  
**[MANDATORY]**

### API key authentication (gateway endpoints)

```
Middleware execution order per request:
  1. Extract Bearer token from Authorization header
  2. SHA-256 hash the token value
  3. SISMEMBER revoked_keys (Redis SET) → if member: 401 api_key_revoked
  4. SELECT user_id, tier, api_key_expires_at, status
       FROM users WHERE api_key_hash = $1 AND status = 'active'
     → if no row: 401 invalid_api_key
  5. Check api_key_expires_at → if expired: 401 api_key_expired
  6. Attach user_id and tier to request context
  7. Proceed to rate limit check
```

- API key lookup uses the Redis model registry cache first (tier lookup via `tier:{user_id}`), falling back to PostgreSQL.
- The SHA-256 hash is computed in the gateway process; the plaintext key never touches the database layer.
- Authentication middleware latency target: **< 5ms P95** (Redis path).

### JWT authentication (admin/config endpoints)

- JWTs are signed with **RS256** (RSA 2048-bit private key stored in AWS Secrets Manager).
- The gateway holds only the public key for verification; private key never leaves AWS SM.
- JWT validation: signature → expiry → role claim presence → role authorisation for the requested endpoint.
- Invalid or tampered JWTs return `401 Unauthorized`; missing role for endpoint returns `403 Forbidden`.

---

## 3. Encryption in Transit

**RFP reference:** §5.5 — TLS 1.3 mandatory for all external and internal service-to-service communication.  
**[MANDATORY]**

### External traffic (client → gateway)

| Control | Specification |
|---|---|
| Protocol | TLS 1.3 only; TLS 1.2 and below rejected |
| Cipher suites | `TLS_AES_256_GCM_SHA384`, `TLS_CHACHA20_POLY1305_SHA256` |
| Certificate | AWS ACM-managed certificate; auto-renewed |
| HSTS | `Strict-Transport-Security: max-age=31536000; includeSubDomains` |
| HTTP redirect | All port-80 requests receive `301` to HTTPS; no plaintext data accepted |
| Certificate pinning | Not enforced client-side (managed service context); CA validation enforced |

### Internal traffic (service-to-service within Kubernetes)

| Control | Specification |
|---|---|
| Protocol | mTLS 1.3 for all pod-to-pod communication |
| Implementation | AWS App Mesh / Istio sidecar (service mesh); certificates issued by ACM PCA |
| Certificate rotation | Automatic; 24-hour leaf certificate TTL |
| Enforcement | Kubernetes NetworkPolicy denies plaintext inter-pod traffic on gateway namespace |
| Database connections | TLS 1.3 to AWS RDS PostgreSQL (`sslmode=verify-full`) |
| Redis connections | TLS 1.3 to AWS ElastiCache Redis (`tls=true`) |
| RabbitMQ connections | AMQPS (AMQP over TLS 1.3) to RabbitMQ cluster |
| Qdrant connections | TLS 1.3; mTLS enforced within cluster |
| AWS Secrets Manager | HTTPS via AWS SDK; VPC endpoint (no public internet path) |

### Verification artefact

Deployment manifests must include `tls_policy: STRICT` in the service mesh configuration. Compliance is verified during CI/CD pipeline (`ssl-check` job) and reported in the Phase 5 evidence package.

---

## 4. Encryption at Rest

**RFP reference:** §5.5 — AES-256 for all database storage; API keys stored as one-way hashes only.  
**[MANDATORY]**

| Storage | Encryption | Key management |
|---|---|---|
| AWS RDS PostgreSQL | AES-256 (AWS-managed RDS encryption enabled at cluster creation) | AWS KMS CMK (`llm-gateway-rds-key`); annual rotation |
| AWS ElastiCache Redis | AES-256 (ElastiCache encryption at rest enabled) | AWS KMS CMK (`llm-gateway-redis-key`); annual rotation |
| Qdrant (vector store) | AES-256 (EBS volume encryption on EC2/EKS node group) | AWS KMS CMK (`llm-gateway-qdrant-key`); annual rotation |
| RabbitMQ (EBS volumes) | AES-256 (EBS volume encryption on EKS node group) | AWS KMS CMK (`llm-gateway-queue-key`); annual rotation |
| S3 (archive, exports) | AES-256 (SSE-KMS) | AWS KMS CMK (`llm-gateway-s3-key`); annual rotation |
| Application logs (CloudWatch) | AES-256 (CloudWatch log group KMS encryption) | AWS KMS CMK (`llm-gateway-logs-key`) |
| API keys | SHA-256 one-way hash; plaintext never persisted | Not applicable (one-way; no key needed) |

### KMS key policy

- Each KMS CMK grants `kms:Decrypt` and `kms:GenerateDataKey` only to the gateway's IAM role (`llm-gateway-app-role`).
- Key administrators are restricted to the security team IAM role (`llm-gateway-security-role`).
- CloudTrail logs every KMS API call; anomalous decrypt volumes trigger a CloudWatch alarm.

---

## 5. API Key Lifecycle

**RFP reference:** §5.5 — Keys rotatable and revocable without service restart; configurable expiry.  
**[MANDATORY]**

### Key generation

```
1. Generate 32 cryptographically random bytes (os.urandom(32) / crypto.randomBytes(32))
2. Base64URL-encode → 43-char opaque token
3. Prepend tier prefix: llmgw_fr_ (free) | llmgw_ba_ (basic) | llmgw_pr_ (pro) | llmgw_en_ (enterprise)
4. Final key format: llmgw_{tier_prefix}_{43-char-token}  (total: ~58 chars)
5. SHA-256 hash the full key → stored in users.api_key_hash
6. Return plaintext key to caller ONCE; never stored
```

### Key rotation (zero-downtime)

```
1. POST /v1/users/{user_id}/api-key/rotate  (admin role required)
2. Generate new key (steps 1–5 above)
3. Write new api_key_hash to users table
4. Set old key's grace period: previous_key_revokes_at = now() + grace_period_minutes
5. During grace period: BOTH old and new hashes accepted (stored in Redis SET active_keys:{user_id})
6. After grace period: old hash moved to revoked_keys SET; active_keys entry removed
7. Write api_key_rotated audit record
8. Return new plaintext key to admin caller ONCE
```

### Key revocation (immediate, zero-downtime)

```
1. DELETE /v1/users/{user_id}/api-key  (admin role required)
2. SADD revoked_keys {sha256_hash}  (Redis SET; checked O(1) on every auth request)
3. Set users.api_key_revoked_at = now()
4. Write api_key_revoked audit record
5. In-flight requests using the key complete normally; new requests receive 401 api_key_revoked
```

### Key expiry enforcement

- `api_key_expires_at` is checked by the authentication middleware on every request.
- 30 days before expiry: gateway sends a warning notification to `contact_email`.
- 7 days before expiry: second warning notification sent.
- On expiry: key treated as revoked; `401 api_key_expired` returned.

---

## 6. AWS Secrets Manager Integration

**RFP reference:** §5.5 — All credentials managed via a dedicated secrets manager; no secrets in code, images, or env files.  
**[MANDATORY]**

### Secret inventory

| Secret name (AWS SM path) | Contents | Rotation cadence |
|---|---|---|
| `llm-gateway/prod/db/postgres` | `{ host, port, dbname, username, password }` | 90 days (automated via RDS rotation Lambda) |
| `llm-gateway/prod/redis/auth` | `{ auth_token }` | 90 days |
| `llm-gateway/prod/rabbitmq/credentials` | `{ username, password, vhost }` | 90 days |
| `llm-gateway/prod/qdrant/api-key` | `{ api_key }` | 90 days |
| `llm-gateway/prod/jwt/private-key` | RSA 2048-bit PEM private key for JWT signing | 180 days |
| `llm-gateway/prod/providers/openai` | `{ api_key }` | On-demand (provider key rotation) |
| `llm-gateway/prod/providers/anthropic` | `{ api_key }` | On-demand |
| `llm-gateway/prod/providers/google` | `{ api_key, project_id }` | On-demand |
| `llm-gateway/prod/providers/azure-openai` | `{ api_key, endpoint, deployment_id }` | On-demand |

### Runtime injection pattern

```
At pod startup (init container):
  1. IAM role (IRSA) grants GetSecretValue on specific secret ARNs
  2. AWS SM SDK fetches secret JSON
  3. Secret values injected into process environment via ExternalSecret CR
     (External Secrets Operator syncs to Kubernetes Secret; mounted as env vars)
  4. Kubernetes Secret is namespace-scoped; not committed to git

Prohibited patterns (enforced by CI/CD policy gate):
  - Hardcoded credentials in any source file
  - Credentials in Dockerfile ENV or ARG
  - Credentials in Helm values.yaml committed to git
  - .env files committed to git (pre-commit hook blocks .env files)
```

### Rotation workflow

```
Automated rotation (database passwords, Redis auth):
  1. AWS SM triggers rotation Lambda on schedule
  2. Lambda generates new credential
  3. Lambda updates target service (RDS password, ElastiCache auth token)
  4. Lambda updates secret version in AWS SM
  5. External Secrets Operator detects new version (60s polling interval)
  6. Kubernetes Secret updated; pods perform rolling restart (zero-downtime)

Manual rotation (provider API keys):
  1. Security engineer generates new key from provider console
  2. Updates secret in AWS SM via CLI (never via console paste into source)
  3. External Secrets Operator propagates within 60s
  4. Old key revoked at provider after propagation confirmed
  5. Rotation event logged in audit trail
```

### Break-glass procedure

In the event of a suspected credential compromise:

```
1. Security engineer assumes break-glass IAM role (llm-gateway-break-glass-role)
   → requires MFA + approval in AWS IAM Identity Center
2. Immediately revoke compromised credential at source (provider console / RDS / Redis)
3. Generate replacement credential
4. Update AWS SM secret (forced rotation, bypassing schedule)
5. External Secrets Operator propagates within 60s; pods hot-reload credentials
6. File security incident report; notify security team lead
7. CloudTrail break-glass role assumption is alerted within 5 minutes via CloudWatch alarm
```

---

## 7. Input Validation Standards

**RFP reference:** §5.5 — All inbound inputs validated and sanitised; protection against injection and XSS.  
**[MANDATORY]**

### Validation layers

| Layer | Control | Implementation |
|---|---|---|
| Schema validation | All request bodies validated against Pydantic models (Python) before any processing | Pydantic v2 with strict mode; `422 Unprocessable Entity` on validation failure |
| Header validation | NFR headers validated against allowed enum values at middleware level | Reject unknown values with `400 invalid_nfr_header` |
| String length limits | All string fields capped at defined maximum lengths | Enforced in Pydantic model `max_length` constraints |
| SQL injection | No raw SQL construction from user input; ORM (SQLAlchemy) with parameterised queries only | CI/CD SAST rule: reject any string concatenation into SQL |
| Prompt injection | User prompt content is never interpolated into analytics SQL queries or system prompts without sandboxing | Analytics chat uses LLM-generated SQL validated against an allowlist schema before execution |
| XSS (Config UI) | React renders user content as text nodes, not `dangerouslySetInnerHTML` | ESLint rule `no-dangerously-set-inner-html` enforced in CI |
| SSRF | Provider URLs are resolved only from the registered model registry; no user-supplied URLs accepted | Model registry endpoint URLs validated against an allowlist at registration time |
| File upload | No file upload endpoints exist in v1 | N/A |

### Field length limits

| Field | Maximum length |
|---|---|
| `messages[].content` per message | 500,000 characters |
| `messages` array | 100 items |
| `Idempotency-Key` header | 128 characters |
| `change_reason` (audit fields) | 1,000 characters |
| `display_name` (user) | 200 characters |
| `contact_email` | 320 characters (RFC 5321) |
| Any free-text field not listed | 2,000 characters |

---

## 8. Audit Logging Specification

**RFP reference:** §5.5 — All API calls, configuration changes, and administrative actions logged with user identity, timestamp, action, and affected resource.  
**[MANDATORY]**

### Log schema (structured JSON to CloudWatch Logs)

Every log entry emitted by the gateway uses this structure:

```json
{
  "timestamp":    "ISO-8601",
  "level":        "INFO | WARN | ERROR",
  "service":      "gateway | config-api | analytics | queue-worker",
  "request_id":   "uuid",
  "trace_id":     "otel-trace-id",
  "span_id":      "otel-span-id",
  "event_type":   "api_request | auth_failure | config_change | rate_limit_hit | failover | cache_hit | cache_miss | queue_enqueue | queue_complete | queue_dead_letter | admin_action",
  "actor": {
    "user_id":    "uuid | null",
    "role":       "user | admin | read-only | system",
    "ip":         "x.x.x.x",
    "api_key_prefix": "llmgw_pr_****8f2a | null"
  },
  "http": {
    "method":     "POST",
    "path":       "/v1/chat/completions",
    "status":     200,
    "latency_ms": 843
  },
  "data": {}
}
```

### What is NOT logged (privacy controls)

| Prohibited field | Reason |
|---|---|
| Plaintext `messages[].content` (prompt text) | Prompt content must not appear in operational logs (RFP §5.5 Data Privacy) |
| Plaintext API keys | Never logged; only `api_key_prefix` (first 12 chars of hash-prefixed display form) |
| `response_payload` content | LLM response text not logged; only token counts and metadata |
| `contact_email` in plaintext | Logged only as SHA-256 hash in audit records |

> **Note:** Prompt redaction policy for semantic cache access controls is a separate governance decision (deferred — Q4). The controls above apply to operational log pipelines.

### Log retention (CloudWatch)

| Log group | Retention |
|---|---|
| `/llm-gateway/access` | 90 days |
| `/llm-gateway/audit` | 7 years (aligned with DC-005 audit trail) |
| `/llm-gateway/errors` | 180 days |
| `/llm-gateway/security` | 7 years |

---

## 9. CI/CD Security Gates

**RFP reference:** §5.5 — Zero critical/high vulnerabilities at delivery; automated static analysis scan.  
**[MANDATORY]**

### Pipeline security stages

Every pull request and merge to `main` must pass all of the following gates before merge is permitted:

| Gate | Tool | Failure policy |
|---|---|---|
| **SAST — Python** | Bandit (severity: MEDIUM+) | Block merge on HIGH or CRITICAL finding |
| **SAST — JavaScript/TypeScript** | ESLint security plugin + Semgrep | Block merge on HIGH or CRITICAL finding |
| **Dependency vulnerability scan** | `pip-audit` (Python) + `npm audit` (Node) | Block merge on HIGH or CRITICAL CVE |
| **Container image scan** | AWS ECR image scanning (Trivy) | Block deployment on HIGH or CRITICAL CVE |
| **Secret detection** | `detect-secrets` pre-commit hook + Trufflehog in CI | Block merge on any detected credential |
| **IaC security scan** | Checkov on Terraform/Helm charts | Block merge on HIGH finding |
| **Licence compliance** | `pip-licenses` + `license-checker` | Block merge on GPL or unknown licence |
| **OWASP Dependency Check** | Run on release branch builds | Block release on CRITICAL CVE |

### Vulnerability threshold at delivery (Phase 5 gate)

```
Critical CVEs:  0 (zero tolerance)
High CVEs:      0 (zero tolerance)
Medium CVEs:    ≤ 5, each with documented accepted-risk entry in risk register
Low CVEs:       No threshold; tracked in backlog
```

Evidence package for Phase 5 submission must include:
- SAST scan report (last run before submission)
- Container image scan report for all produced images
- Dependency scan report
- Risk register entries for any accepted medium CVEs

---

## 10. Vulnerability Baseline

**RFP reference:** §5.5 — Zero critical or high-severity vulnerabilities at point of delivery.

### Secure coding standards enforced

| Standard | Enforcement mechanism |
|---|---|
| No `eval()` or dynamic code execution | Bandit `B307`, ESLint `no-eval` |
| No hardcoded credentials | `detect-secrets` + Trufflehog |
| No raw SQL string concatenation | Bandit `B608`; SQLAlchemy ORM mandatory |
| No `subprocess` with shell=True | Bandit `B602`, `B603` |
| No `pickle` deserialisation of untrusted data | Bandit `B301`, `B403` |
| No `assert` for security checks | Bandit `B101` |
| HTTPS-only external calls | Bandit `B310`; requests library `verify=True` enforced |
| Dependency pinning | All `requirements.txt` and `package.json` use exact versions; Dependabot enabled |

---

## 11. Security Control Traceability

| RFP §5.5 Requirement | Control | Section | Status |
|---|---|---|---|
| API key authentication on all gateway endpoints | SHA-256 hashed key lookup in Redis + PostgreSQL | §2 | Specified |
| JWT session auth for Config UI | RS256 JWT; public key verification; role claim | §2 | Specified |
| RBAC: `user`, `admin`, `read-only` | Endpoint-level permission matrix | §1 | Specified |
| TLS 1.3 external traffic | ACM certificate; TLS 1.3-only; HSTS | §3 | Specified |
| mTLS internal traffic | Service mesh (App Mesh / Istio); ACM PCA | §3 | Specified |
| AES-256 at rest | AWS KMS CMK per data store | §4 | Specified |
| API keys as one-way hash | SHA-256; plaintext never persisted | §4, §5 | Specified |
| Key rotation without restart | Grace period rotation; Redis active_keys SET | §5 | Specified |
| Key revocation without restart | SADD revoked_keys; O(1) check per request | §5 | Specified |
| Configurable key expiry | `api_key_expires_at`; 30-day + 7-day warnings | §5 | Specified |
| Dedicated secrets manager | AWS Secrets Manager; External Secrets Operator | §6 | Specified |
| No secrets in code / images / env files | pre-commit hook; CI Trufflehog; prohibited patterns | §6 | Specified |
| Input validation + injection protection | Pydantic strict mode; ORM; no raw SQL | §7 | Specified |
| XSS protection | React text nodes; ESLint rule | §7 | Specified |
| Audit logging (all API calls + admin actions) | Structured JSON log; CloudWatch; DC-005 | §8 | Specified |
| Prompt content not in operational logs | Prohibited fields list in log schema | §8 | Specified |
| Zero critical/high CVEs at delivery | CI/CD gate: SAST + image scan + dep scan | §9, §10 | Specified |
| Automated static analysis | Bandit + ESLint + Semgrep + Checkov | §9 | Specified |
