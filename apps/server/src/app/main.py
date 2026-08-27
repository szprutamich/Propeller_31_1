from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import admin, analytics, auth, cache, chat, health, models, routing, users
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine
from app.schemas.common import GatewayError
from app.services.queue_service import queue_manager

app = FastAPI(title=settings.PROJECT_NAME, version=settings.VERSION)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(GatewayError)
async def gateway_error_handler(request: Request, exc: GatewayError) -> JSONResponse:
    """Renders every raised GatewayError per the common error model (API Contract §4)."""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {"code": exc.code, "message": exc.message, "details": exc.details},
            "request_id": request.headers.get("X-Request-Id", ""),
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        },
    )


@app.on_event("startup")
async def on_startup() -> None:
    # POC substitution (ADR-004): create SQLite tables directly instead of running
    # Alembic migrations against RDS PostgreSQL.
    Base.metadata.create_all(bind=engine)
    queue_manager.start()


@app.on_event("shutdown")
async def on_shutdown() -> None:
    await queue_manager.stop()


# Gateway API (API-key auth) -- API Contract §5, §6
app.include_router(chat.router, prefix="/v1", tags=["gateway"])

# Health -- no auth -- API Contract §7
app.include_router(health.router, prefix="/v1", tags=["health"])

# POC-only login (issues the JWT used by every endpoint below) -- see routes/auth.py docstring
app.include_router(auth.router, prefix="/v1", tags=["auth"])

# Admin / Config / Analytics API (JWT auth) -- API Contract §8-13a
app.include_router(cache.router, prefix="/v1", tags=["cache"])
app.include_router(analytics.router, prefix="/v1", tags=["analytics"])
app.include_router(models.router, prefix="/v1", tags=["models"])
app.include_router(routing.router, prefix="/v1", tags=["routing"])
app.include_router(users.router, prefix="/v1", tags=["users"])
app.include_router(admin.router, prefix="/v1", tags=["admin"])


@app.get("/health")
def legacy_health_check():
    """Kept for infra/load-balancer probes that expect a bare /health path."""
    return {"status": "ok"}
