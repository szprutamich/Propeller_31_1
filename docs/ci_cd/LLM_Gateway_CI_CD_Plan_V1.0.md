# CI/CD Plan

## Overview

This document describes the Continuous Integration and Continuous Deployment (CI/CD) strategy for the **my-monorepo** project — a full-stack monorepo consisting of:

- **`apps/ui`** — Vite-based JavaScript frontend
- **`apps/server`** — Python FastAPI backend with PostgreSQL

---

## Goals

- Automate testing, linting, and building on every pull request
- Ensure only passing, reviewed code is merged to `main`
- Deploy the frontend and backend independently but in a coordinated manner
- Maintain fast feedback loops for developers
- Enforce code quality gates before production releases

---

## Branching Strategy

```
main          ← production-ready, protected branch
staging       ← pre-production integration branch
develop       ← active development integration
feature/*     ← individual feature branches
fix/*         ← bug fix branches
hotfix/*      ← urgent production fixes
```

### Rules
- Direct pushes to `main` and `staging` are **blocked**
- All merges require at least **1 approved review**
- All CI checks must pass before merging
- `hotfix/*` branches may be merged directly to `main` with expedited review

---

## Pipeline Stages

### 1. Continuous Integration (on every PR / push)

```mermaid
flowchart LR
    A[Push / PR] --> B[Trigger CI]
    B --> C{Changed Path?}
    C -->|apps/ui/**| D[Frontend Pipeline]
    C -->|apps/server/**| E[Backend Pipeline]
    C -->|Both| F[Full Pipeline]
    D --> G[Lint & Type Check]
    E --> H[Lint & Type Check]
    G --> I[Unit Tests]
    H --> J[Unit Tests]
    I --> K[Build]
    J --> L[Integration Tests]
    K --> M[E2E Tests]
    L --> N[All Checks Pass]
    M --> N
```

---

### 2. Frontend Pipeline (`apps/ui`)

| Step | Tool | Command |
|---|---|---|
| Install Dependencies | npm | `npm ci` |
| Lint | ESLint | `npm run lint --workspace=apps/ui` |
| Unit Tests | Vitest | `npm run test --workspace=apps/ui` |
| Build | Vite | `npm run build --workspace=apps/ui` |
| E2E Tests | Playwright / Cypress | `npm run e2e --workspace=apps/ui` |
| Upload Artifacts | CI artifact store | `dist/` folder |

**Trigger:** Any change under `apps/ui/**` or `package.json`

---

### 3. Backend Pipeline (`apps/server`)

| Step | Tool | Command |
|---|---|---|
| Install Dependencies | pip | `pip install -e .[dev]` |
| Lint | Ruff | `ruff check .` |
| Format Check | Ruff | `ruff format --check .` |
| Type Check | mypy | `mypy src/` |
| Unit Tests | pytest | `pytest tests/` |
| Integration Tests | pytest + testcontainers | `pytest tests/integration/` |
| Build Docker Image | Docker | `docker build -t server:$SHA .` |

**Trigger:** Any change under `apps/server/**`

---

### 4. Continuous Deployment

#### Environments

| Environment | Branch | Trigger | Approval |
|---|---|---|---|
| Development | `develop` | Auto on merge | None |
| Staging | `staging` | Auto on merge | None |
| Production | `main` | Auto on merge | Manual gate required |

#### Deployment Flow

```mermaid
flowchart TD
    A[Merge to main] --> B[CI Pipeline Passes]
    B --> C[Build Docker Image - Server]
    B --> D[Build Static Assets - UI]
    C --> E[Push Image to Registry]
    D --> F[Upload to CDN / S3]
    E --> G[Manual Approval Gate]
    F --> G
    G --> H[Run DB Migrations - Alembic]
    H --> I[Deploy Server - Rolling Update]
    I --> J[Health Check]
    J -->|Pass| K[Mark Deployment Successful]
    J -->|Fail| L[Automatic Rollback]
    K --> M[Notify Team]
    L --> M
```

---

## GitHub Actions Workflow Structure

```
.github/
  workflows/
    ci-frontend.yml        # Frontend lint, test, build
    ci-backend.yml         # Backend lint, type-check, test
    deploy-staging.yml     # Deploy to staging on merge to staging
    deploy-production.yml  # Deploy to production on merge to main
    db-migration.yml       # Run Alembic migrations
```

### Example: Backend CI (`ci-backend.yml`)

```yaml
name: Backend CI

on:
  push:
    paths:
      - 'apps/server/**'
  pull_request:
    paths:
      - 'apps/server/**'

jobs:
  lint-and-test:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: apps/server

    services:
      postgres:
        image: postgres:16
        env:
          POSTGRES_USER: test
          POSTGRES_PASSWORD: test
          POSTGRES_DB: testdb
        ports:
          - 5432:5432
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5

    steps:
      - uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
          cache: 'pip'

      - name: Install dependencies
        run: pip install -e .[dev]

      - name: Ruff lint
        run: ruff check .

      - name: Ruff format check
        run: ruff format --check .

      - name: mypy type check
        run: mypy src/

      - name: Run tests
        run: pytest tests/
        env:
          DATABASE_URL: postgresql://test:test@localhost:5432/testdb
```

### Example: Frontend CI (`ci-frontend.yml`)

```yaml
name: Frontend CI

on:
  push:
    paths:
      - 'apps/ui/**'
      - 'package.json'
  pull_request:
    paths:
      - 'apps/ui/**'

jobs:
  lint-test-build:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - name: Setup Node.js
        uses: actions/setup-node@v4
        with:
          node-version: '20'
          cache: 'npm'

      - name: Install dependencies
        run: npm ci

      - name: Lint
        run: npm run lint

      - name: Run unit tests
        run: npm run test:ui

      - name: Build
        run: npm run build:ui

      - name: Upload build artifacts
        uses: actions/upload-artifact@v4
        with:
          name: ui-dist
          path: apps/ui/dist/
```

---

## Database Migration Strategy

- Migrations are managed with **Alembic**
- Migrations run **before** new server instances start (pre-deploy hook)
- All migrations must be **backward compatible** (no destructive column drops in the same release)
- Rollback migrations are written alongside each forward migration

```bash
# Applied automatically during deploy
alembic upgrade head

# Manual rollback if needed
alembic downgrade -1
```

---

## Secret Management

| Secret | Storage |
|---|---|
| Database credentials | GitHub Secrets / Vault |
| JWT secret key | GitHub Secrets / Vault |
| Docker registry token | GitHub Secrets |
| Cloud provider credentials | GitHub OIDC / IAM Role |

- Secrets are **never** stored in code or committed to the repository
- Rotate secrets every 90 days or immediately on suspected exposure
- Use environment-specific secrets (dev/staging/prod are isolated)

---

## Notifications & Monitoring

- **Slack / Teams** notification on deployment success or failure
- **PagerDuty** alert on production deployment failure
- Deployment status badges in `README.md`
- Post-deploy smoke tests run automatically after every production deployment

---

## Quality Gates Summary

| Gate | Required to Merge | Required to Deploy |
|---|---|---|
| All CI checks pass | ✅ | ✅ |
| Code review approved | ✅ | ✅ |
| No high-severity security scan findings | ✅ | ✅ |
| Test coverage ≥ 80% | ✅ | ✅ |
| Build artifact produced successfully | ✅ | ✅ |
| Manual approval (production only) | ❌ | ✅ |
