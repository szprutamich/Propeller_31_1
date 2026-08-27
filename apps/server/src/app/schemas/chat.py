"""Schemas for POST /v1/chat/completions per docs/LLM_Gateway_API_Contract_V1.0.md §5."""
from typing import Literal, Optional
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatCompletionRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)
    temperature: float = Field(default=1.0, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=1)
    stream: bool = False
    stop: Optional[list[str]] = None
    top_p: float = Field(default=1.0, ge=0.0, le=1.0)
    frequency_penalty: float = Field(default=0.0, ge=-2.0, le=2.0)
    presence_penalty: float = Field(default=0.0, ge=-2.0, le=2.0)


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ChoiceMessage(BaseModel):
    role: str
    content: str


class Choice(BaseModel):
    index: int
    message: ChoiceMessage
    finish_reason: str


class CompletionMetadata(BaseModel):
    cache_hit: bool
    similarity_score: Optional[float] = None
    cache_age_seconds: Optional[int] = None
    latency_ms: int
    gateway_overhead_ms: int
    cost_usd: float
    failover_attempts: int
    failover_chain: list = []
    selected_model: str
    selected_provider: str
    selected_reason: str
    nfr_latency: str
    nfr_cost: str
    nfr_accuracy: str
    request_id: str
    queue_id: Optional[str] = None


class ChatCompletionResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int
    model: str
    provider: str
    choices: list[Choice]
    usage: Usage
    metadata: CompletionMetadata


class QueuedResponse(BaseModel):
    queue_id: str
    status: str = "queued"
    status_url: str
    retry_after_seconds: float
    position_estimate: int
    tier: str
    enqueued_at: str
    expires_at: str
    request_id: str


class QueueStatusResponse(BaseModel):
    queue_id: str
    status: str
    tier: str
    enqueued_at: str
    expires_at: str
    processing_started_at: Optional[str] = None
    completed_at: Optional[str] = None
    retry_count: int = 0
    result: Optional[ChatCompletionResponse] = None
    error: Optional[dict] = None
