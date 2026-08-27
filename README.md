# LLM Gateway Platform

This repository contains a proof-of-concept implementation of an **intelligent LLM gateway**: a unified control and access layer between applications and LLM providers. It exposes an OpenAI-compatible chat-completions API so client applications can send prompts without coupling directly to a specific provider or model.

The gateway evaluates latency, cost, and accuracy requirements from request headers, ranks registered models, invokes the selected provider, and falls back when a model or provider fails. It also demonstrates semantic caching, tier-aware rate limiting and queueing, API-key authentication, usage tracking, and operational configuration through a React administration UI.

The implementation is intentionally POC-first. SQLite and in-memory services are used for local execution, while the [`docs/`](docs/) directory contains the production-oriented architecture, API contracts, data governance, security, observability, and AWS deployment specifications.

## What the POC demonstrates

- **NFR-based model selection** — reads `X-NFR-Latency`, `X-NFR-Cost`, and `X-NFR-Accuracy` headers and ranks active models accordingly.
- **Provider abstraction** — normalizes chat completions behind an OpenRouter-compatible provider interface.
- **Automatic failover** — retries configured models/providers and exposes failover attempts and provider metadata in the response.
- **Semantic caching** — detects similar prompts and returns cached responses without another provider call.
- **Tier-aware throttling** — enforces API-key and user-tier limits, with priority queueing when requests exceed the local limit.
- **Model management** — enables or disables registered models and simulates or cancels provider/model failures from the UI.
- **Cost and usage analytics** — tracks tokens, estimated cost, latency, cache savings, model distribution, tiers, and error rates.
- **Administrative access** — provides JWT login, API-key management, protected configuration routes, and the user-facing playground.

## Repository structure

```
Propeller_31_1/
├─ apps/
│  ├─ ui/      # React + Vite administration UI and API playground
│  └─ server/  # Python + FastAPI gateway implementation
├─ packages/
│  └─ db/      # Database package and migration conventions
├─ docs/
│  ├─ rfp/             # Platform request for proposal
│  ├─ architecture/    # Architecture, API/data contracts, security, and NFR specs
│  ├─ adr/             # Architecture decision records
│  └─ others/          # Delivery, operations, cost, and validation plans
├─ start-apps.ps1       # Windows launcher for the UI and server
└─ openrouter.py        # Standalone OpenRouter API example
```

## Technology stack

| Layer | POC technology |
|---|---|
| Frontend | React 18, Vite, React Router, Recharts, Zustand |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy |
| Database | SQLite for local POC persistence; PostgreSQL/Alembic target |
| Provider integration | OpenRouter API with an embeddable provider abstraction |
| Testing | Pytest, Vitest, React Testing Library, Playwright |
| CI/CD | GitHub Actions |

## Running the POC on Windows 11

### Terminal 1 - server

#### Set up OpenRouter
1. Create a free OpenRouter account and get the API token.
2. Create an environment file by renaming apps\server\.env.example to apps\server\.env
3. Set the API token (obtained in #1) as the value of the parameter OPENROUTER_API_KEY.

#### Steps to run it first time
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

#### Steps to run after first time
1. .venv\Scripts\activate
2. uvicorn app.main:app --reload --app-dir src --port 8000
 
### Terminal 2 - client
1. Open cmd
2. cd apps/ui 
3. npm install (only for the first time and after adding any new dependency)
4. npm run dev
5. Then visit http://localhost:5173
6. Log in with admin@llmgateway.local / admin123 (or viewer@llmgateway.local / viewer123 for read-only)
7. Use one of the seeded API keys (llmgw_pr_..., etc.) in the Playground.

On Windows, the repository root also provides `.\start-apps.ps1`, which opens separate backend and frontend terminals.
 