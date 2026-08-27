# ADR-002: Data and State Architecture (PostgreSQL + Redis + Vector Store)

**Status:** Accepted  
**Date:** 2026-08-27

## Context

The RFP mandates PostgreSQL and Redis, plus semantic similarity support and durable operational/audit data.

## Decision

- **PostgreSQL** as system of record (requests, users/tiers, config, audit, analytics aggregates).
- **Redis** for hot operational state (rate limits, queue state, circuit breaker state, short-lived coordination).
- **Vector store** for semantic lookup and embedding-index operations.

## Alternatives considered

1. PostgreSQL-only architecture  
2. Redis-only operational + analytics storage  
3. In-memory cache/state for non-POC environments

## Consequences

- **Pros:** clear data ownership, strong operational performance, scalable semantic retrieval.  
- **Cons:** multi-store operational overhead and migration complexity from POC stack.
