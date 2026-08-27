# System Context Diagram

```
         ┌─────────────────────────────────────────────────────────┐
         │                   my-monorepo System                    │
         │                                                         │
         │  ┌───────────────┐        ┌───────────────────────┐    │
         │  │  React UI     │──────▶│   FastAPI Server       │    │
         │  │  (apps/ui)    │  REST  │   (apps/server)        │    │
         │  └───────────────┘        └──────────┬────────────┘    │
         │                                       │ SQLAlchemy      │
         │                            ┌──────────▼────────────┐   │
         │                            │  PostgreSQL DB         │   │
         │                            │  (packages/db)         │   │
         │                            └───────────────────────┘   │
         └─────────────────────────────────────────────────────────┘
                  │                          │
         ┌────────▼──────┐        ┌──────────▼──────────┐
         │  End User      │        │  DevOps / CI         │
         │  (Browser)     │        │  (GitHub Actions)    │
         └───────────────┘        └─────────────────────┘
```

## External Actors

| Actor           | Interaction                                       |
|-----------------|---------------------------------------------------|
| End User        | Uses browser to access the React SPA              |
| DevOps / CI     | Triggers GitHub Actions on push / PR              |
| Admin           | Runs DB migrations via Alembic CLI                |
