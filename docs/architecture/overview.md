# Architecture Overview

## System Summary
This monorepo contains three main packages:

| Package         | Technology              | Responsibility              |
|-----------------|-------------------------|-----------------------------|
| `apps/ui`       | React + Vite            | Frontend SPA                |
| `apps/server`   | Python + FastAPI        | REST API backend            |
| `packages/db`   | PostgreSQL + Alembic    | Database schema & migrations|

## High-Level Architecture
```
┌─────────────────────────────────────────────┐
│                  Browser                    │
│           React SPA (apps/ui)               │
└─────────────────┬───────────────────────────┘
                  │ HTTP / REST
                  ▼
┌─────────────────────────────────────────────┐
│          FastAPI Server (apps/server)        │
│  ┌──────────┐ ┌──────────┐ ┌────────────┐  │
│  │   Auth   │ │  Users   │ │   Orders   │  │
│  │  Router  │ │  Router  │ │   Router   │  │
│  └────┬─────┘ └────┬─────┘ └─────┬──────┘  │
│       │             │             │          │
│  ┌────▼─────────────▼─────────────▼──────┐  │
│  │           Service Layer               │  │
│  └────────────────┬──────────────────────┘  │
│                   │                          │
│  ┌────────────────▼──────────────────────┐  │
│  │         Repository Layer              │  │
│  └────────────────┬──────────────────────┘  │
└───────────────────┼──────────────────────────┘
                    │ SQLAlchemy ORM
                    ▼
┌─────────────────────────────────────────────┐
│         PostgreSQL (packages/db)             │
│   users table │ orders table                 │
└─────────────────────────────────────────────┘
```

## Cross-Cutting Concerns
- **Auth:** JWT tokens issued at login, validated via FastAPI dependency
- **Logging:** Structured logs via Python `logging` module
- **Config:** Environment variables via `pydantic-settings`
- **CORS:** Configured in FastAPI middleware for React dev server
