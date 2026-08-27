# ADR-001: Database Transaction Strategy

## Status
Accepted

## Context
The FastAPI server needs a consistent approach to managing database transactions across all repository operations to avoid partial writes and data corruption.

## Decision
Use **SQLAlchemy's Unit of Work pattern** via `Session.commit()` and `Session.rollback()` inside each repository method. The session is injected via FastAPI's dependency injection (`get_db`) and scoped per HTTP request.

## Consequences
- Each request gets its own session — no shared state between requests
- Transactions are committed explicitly in each repository write method
- Rollbacks happen automatically when the session context exits on error
