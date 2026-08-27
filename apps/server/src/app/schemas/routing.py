"""Schemas for GET/PUT /v1/routing per docs/LLM_Gateway_API_Contract_V1.0.md §11."""
from typing import Optional
from pydantic import BaseModel


class FailoverLevel(BaseModel):
    level: int
    description: str
    models: list[str]


class NfrCombination(BaseModel):
    latency: str
    cost: str
    accuracy: str


class NfrMappingEntry(BaseModel):
    nfr: NfrCombination
    primary: str
    fallbacks: list[str]


class RoutingConfigOut(BaseModel):
    failover_chain: list[FailoverLevel]
    nfr_mapping: list[NfrMappingEntry]
    similarity_threshold: float
    scoring_weights: dict
    propagated_at: str


class RoutingConfigUpdateRequest(BaseModel):
    failover_chain: list[FailoverLevel]
    nfr_mapping: list[NfrMappingEntry]
    similarity_threshold: float
    scoring_weights: Optional[dict] = None
    change_reason: str = ""


class RoutingConfigUpdateResponse(BaseModel):
    updated: bool
    propagated_at: str
    propagation_lag_seconds: float
    audit_id: str


class RoutingHistoryEntry(BaseModel):
    config_id: str
    version: int
    is_active: bool
    created_by: str
    created_at: str
    change_reason: Optional[str] = None


class RoutingHistoryResponse(BaseModel):
    history: list[RoutingHistoryEntry]
    total: int
