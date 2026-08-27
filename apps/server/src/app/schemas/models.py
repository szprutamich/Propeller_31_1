"""Schemas for GET/PUT /v1/models per docs/LLM_Gateway_API_Contract_V1.0.md §10."""
from typing import Optional
from pydantic import BaseModel


class ModelCapabilities(BaseModel):
    streaming: bool
    function_calling: bool
    vision: bool


class NfrScores(BaseModel):
    latency: float
    cost: float
    accuracy: float


class ModelOut(BaseModel):
    model_id: str
    provider: str
    family: str
    display_name: str
    provider_model_slug: str
    status: str
    cost_per_1k_input_tokens_usd: float
    cost_per_1k_output_tokens_usd: float
    typical_latency_ms: int
    context_window_tokens: int
    capabilities: ModelCapabilities
    nfr_scores: NfrScores
    updated_at: str


class ModelListResponse(BaseModel):
    models: list[ModelOut]
    total: int


class ModelUpdateRequest(BaseModel):
    status: Optional[str] = None
    cost_per_1k_input_tokens_usd: Optional[float] = None
    cost_per_1k_output_tokens_usd: Optional[float] = None
    nfr_scores: Optional[NfrScores] = None
