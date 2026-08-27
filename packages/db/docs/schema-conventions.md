# Schema Conventions

## Table Naming
- Plural snake_case: `users`, `orders`, `order_items`

## Column Conventions
| Convention         | Example                        |
|--------------------|--------------------------------|
| Primary key        | `id SERIAL PRIMARY KEY`        |
| Foreign keys       | `user_id INTEGER REFERENCES users(id)` |
| Timestamps         | `created_at TIMESTAMPTZ DEFAULT NOW()` |
| Soft delete flag   | `is_active BOOLEAN DEFAULT TRUE` |
| String lengths     | VARCHAR(100) names, VARCHAR(255) emails/urls |

## Migration Naming
- Flyway style: `V{n}__{description}.sql` e.g. `V1__create_users_table.sql`
- One migration per logical change — never edit a committed migration

## Index Conventions
- Always index foreign keys: `CREATE INDEX idx_{table}_{col} ON {table}({col})`
- Unique constraints via `UNIQUE` on column definition
