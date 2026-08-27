"""Schemas for /v1/users per docs/LLM_Gateway_API_Contract_V1.0.md §12."""
from typing import Optional
from pydantic import BaseModel, EmailStr


class QuotaOut(BaseModel):
    daily_limit: Optional[int]
    monthly_limit: Optional[int]
    daily_used: int
    daily_remaining: Optional[int]
    daily_reset_at: str


class UsageTodayOut(BaseModel):
    requests: int
    tokens: int
    cost_usd: float


class UserOut(BaseModel):
    user_id: str
    display_name: str
    tier: str
    status: str
    api_key_prefix: str
    api_key_expires_at: Optional[str] = None
    quota: QuotaOut
    usage_today: UsageTodayOut
    created_at: str
    updated_at: str


class UserListResponse(BaseModel):
    users: list[UserOut]
    total: int
    next_cursor: Optional[str] = None


class UserCreateRequest(BaseModel):
    display_name: str
    tier: str = "free"
    contact_email: EmailStr
    api_key_expires_days: Optional[int] = 365


class UserCreateResponse(BaseModel):
    user_id: str
    display_name: str
    tier: str
    api_key: str
    api_key_prefix: str
    api_key_expires_at: Optional[str] = None
    created_at: str


class TierUpdateRequest(BaseModel):
    tier: str
    change_reason: str = ""


class TierUpdateResponse(BaseModel):
    user_id: str
    previous_tier: str
    new_tier: str
    effective_at: str
    propagation_lag_seconds: float
    audit_id: str


class ApiKeyRotateRequest(BaseModel):
    grace_period_minutes: int = 60
    new_expires_days: Optional[int] = 365


class ApiKeyRotateResponse(BaseModel):
    user_id: str
    new_api_key: str
    new_api_key_prefix: str
    new_api_key_expires_at: Optional[str] = None
    previous_key_revokes_at: str
    audit_id: str


class ApiKeyRevokeResponse(BaseModel):
    user_id: str
    revoked_at: str
    audit_id: str
