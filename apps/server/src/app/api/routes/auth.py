"""
POC-only login endpoint that issues the JWT session tokens referenced throughout
docs/LLM_Gateway_API_Contract_V1.0.md §2 ("JWT session token issued by the
Configuration UI authentication flow").

The API Contract intentionally treats JWT *issuance* as out of scope for the
Gateway's own API surface (§2: "...issued by the Config UI authentication
flow") -- in production this is a separate identity provider (SSO/OIDC) per
docs/LLM_Gateway_Security_Annex_V1.0.md §1. For the POC (ADR-004) we need a
concrete, testable way to obtain a token, so this module adds a minimal
username/password login that issues the exact same JWT shape
(`sub`, `role`, `exp`, `iat`, HS256) the rest of the Admin/Config/Analytics
API already expects and validates. This is a sanctioned POC addition, not a
deviation from the contract -- no `/v1/*` gateway/config endpoint's request
or response shape is changed.
"""
from fastapi import APIRouter
from pydantic import BaseModel

from app.core.security import create_jwt
from app.schemas.common import GatewayError

router = APIRouter()

# Demo credentials seeded by scripts/seed_demo_data.py -- see README "Testing" section.
DEMO_ACCOUNTS = {
    "admin@llmgateway.local": {"password": "admin123", "role": "admin", "user_id": "config-admin"},
    "viewer@llmgateway.local": {"password": "viewer123", "role": "read-only", "user_id": "config-viewer"},
}


class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    expires_at: str


@router.post("/auth/login", response_model=LoginResponse)
def login(body: LoginRequest):
    account = DEMO_ACCOUNTS.get(body.email.lower())
    if account is None or account["password"] != body.password:
        raise GatewayError(401, "invalid_api_key", "Invalid email or password")

    token, expires_at = create_jwt(user_id=account["user_id"], role=account["role"])
    return LoginResponse(
        access_token=token,
        role=account["role"],
        expires_at=expires_at.isoformat().replace("+00:00", "Z"),
    )
