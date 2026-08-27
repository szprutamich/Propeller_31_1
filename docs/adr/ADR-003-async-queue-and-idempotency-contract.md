# ADR-003: Asynchronous Queue Contract and Idempotency

**Status:** Accepted  
**Date:** 2026-08-27

## Context

The RFP requires asynchronous queue semantics including `202 Queued`, `queue_id`, `status_url`, lifecycle states, and idempotency.

## Decision

Adopt an explicit async contract:
- Return `202` with `queue_id`, `status_url`, and `retry_after_seconds`.
- Support request idempotency via `Idempotency-Key`.
- Expose queue lifecycle states: `queued`, `processing`, `completed`, `failed`, `expired`, `dead_lettered`.
- Implement dead-letter behavior and replay policy with auditable status transitions.

## Alternatives considered

1. Synchronous-only handling with direct rejection on throttle  
2. Queue without idempotency or status endpoint

## Consequences

- **Pros:** predictable client integration, safer retries, better operational visibility.  
- **Cons:** additional queue lifecycle complexity and metadata management.
