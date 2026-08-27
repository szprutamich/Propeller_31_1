"""Common error model per docs/LLM_Gateway_API_Contract_V1.0.md §4."""
from typing import Any
from pydantic import BaseModel


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = {}


class ErrorResponse(BaseModel):
    error: ErrorDetail
    request_id: str
    timestamp: str


class GatewayError(Exception):
    """Raised anywhere in the pipeline; caught by a FastAPI exception handler
    and rendered per the common error model."""

    def __init__(self, status_code: int, code: str, message: str, details: dict | None = None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(message)
