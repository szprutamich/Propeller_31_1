"""
Central runtime configuration for the LLM Gateway.

POC substitution note (ADR-004): production targets AWS RDS PostgreSQL,
ElastiCache Redis, RabbitMQ, Qdrant, and AWS Secrets Manager. For Sprints 1-2
this settings object points at SQLite + in-process state + a local .env file,
matching the POC Stack table in docs/architecture/LLM_Gateway_Architecture_Solution_Proposal_V1.1.md §4.2.
"""
from typing import List
from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    PROJECT_NAME: str = "LLM Gateway"
    VERSION: str = "1.1.0-poc"

    # --- Storage (POC: SQLite; PROD: AWS RDS PostgreSQL) ---
    DATABASE_URL: str = "sqlite:///./llm_gateway.db"

    # --- Auth ---
    JWT_SECRET_KEY: str = "changeme-poc-secret-do-not-use-in-prod"
    JWT_ALGORITHM: str = "HS256"  # PROD upgrade path: RS256 + AWS Secrets Manager key
    JWT_ADMIN_TTL_HOURS: int = 8
    JWT_READONLY_TTL_HOURS: int = 12

    ALLOWED_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # --- LLM Provider (OpenRouter; falls back to deterministic mock provider) ---
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_EMBEDDING_MODEL: str = "liquid/lfm-2.5-embedding-350m:free"
    LLM_REQUEST_TIMEOUT_SECONDS: float = 30.0
    OPENROUTER_VERBOSE: bool = False
    # Set to false to skip SSL verification (dev/corporate proxy only — not for production)
    # Or set to a path string pointing to a custom CA bundle e.g. "/etc/ssl/certs/ca.pem"
    OPENROUTER_SSL_VERIFY: bool | str = True

    @field_validator("OPENROUTER_SSL_VERIFY", mode="before")
    @classmethod
    def parse_ssl_verify(cls, v: object) -> bool | str:
        if isinstance(v, str):
            if v.lower() == "false":
                return False
            if v.lower() == "true":
                return True
            # Anything else is treated as a CA bundle file path
            return v
        return v

    # --- Semantic cache ---
    SEMANTIC_CACHE_DEFAULT_THRESHOLD: float = 0.85
    SEMANTIC_CACHE_TTL_SECONDS: int = 7 * 24 * 60 * 60  # 7 days
    SEMANTIC_CACHE_MAX_ENTRIES: int = 5000

    # --- Rate limiting / queue ---
    QUEUE_MAX_WAIT_SECONDS: float = 10.0
    QUEUE_JOB_TTL_SECONDS: int = 30
    QUEUE_STATUS_RETENTION_SECONDS: int = 24 * 60 * 60
    IDEMPOTENCY_KEY_TTL_SECONDS: int = 300

    # --- Circuit breaker ---
    CIRCUIT_BREAKER_FAILURE_THRESHOLD: int = 5
    CIRCUIT_BREAKER_COOLDOWN_SECONDS: int = 60

    class Config:
        env_file = ".env"


settings = Settings()
