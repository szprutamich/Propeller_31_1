# DB Package — Migrations, Seeds & Schemas

Manages all database migration scripts, seed data, and schema definitions.

## Structure
```
db/
├─ migrations/   # Versioned SQL migration scripts (Flyway/Alembic style)
├─ seeds/        # Seed data for local dev and testing
├─ schemas/      # Raw SQL schema definitions (reference only)
├─ tests/        # Migration integrity tests
└─ docs/         # Schema conventions and ADRs
```

## Running Migrations
```bash
# Using Alembic
alembic upgrade head

# Using Flyway
flyway migrate
```
