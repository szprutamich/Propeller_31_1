# Server — Python FastAPI Application

Backend REST API built with **Python + FastAPI + SQLAlchemy**.

## Structure
```
server/
├─ src/app/
│  ├─ api/
│  │  ├─ routes/        # FastAPI routers (users, orders, auth)
│  │  └─ dependencies/  # Shared DI dependencies
│  ├─ core/             # Config, security, logging
│  ├─ models/           # SQLAlchemy ORM models
│  ├─ schemas/          # Pydantic request/response schemas
│  ├─ services/         # Business logic layer
│  ├─ repositories/     # Data access layer
│  ├─ db/               # DB session and base
│  ├─ utils/            # Utility functions
│  └─ main.py           # FastAPI app entrypoint
├─ tests/
│  ├─ unit/             # Unit tests (pytest)
│  └─ integration/      # Integration tests (Testcontainers)
├─ e2e/                 # API-level end-to-end tests
└─ docs/                # Server-specific documentation
```

## Scripts
| Command                        | Description                  |
|--------------------------------|------------------------------|
| `uvicorn src.app.main:app --reload` | Start dev server        |
| `pytest`                       | Run all tests                |
| `pytest tests/unit`            | Run unit tests only          |
| `pytest tests/integration`     | Run integration tests only   |

## How to run (Windows 11)

### Set up OpenRouter
1. Create a free OpenRouter account and get the API token.
2. Create an environment file by renaming apps\server\.env.example to apps\server\.env
3. Set the API token (obtained in #1) as the value of the parameter OPENROUTER_API_KEY.

### Steps to run it first time
1. open cmd
2. powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
3. Reopen cmd and go to apps/server: cd apps/server
4. uv sync
5. .venv\Scripts\activate
6. python scripts/seed_demo_data.py
7. uv add numpy
8. uv sync --extra dev
9. uv add email-validator
10. uvicorn app.main:app --reload --app-dir src --port 8000

### Steps to run after first time
1. .venv\Scripts\activate
2. uvicorn app.main:app --reload --app-dir src --port 8000