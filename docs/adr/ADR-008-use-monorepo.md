# ADR-001: Use Monorepo Structure

## Status
Accepted

## Context
The project consists of three closely related packages: a React frontend, a FastAPI backend, and a shared database migration package. Managing them as separate repositories creates friction in cross-cutting changes, versioning, and CI coordination.

## Decision
Adopt a **monorepo** structure under `my-monorepo/` using npm workspaces for the JS packages and a flat folder convention for the Python server.

## Consequences
- Single pull request can span UI, server, and DB changes atomically
- Shared CI/CD pipeline with per-package jobs
- Developers clone one repo and get the full system
- Requires discipline around package boundaries to avoid tight coupling
