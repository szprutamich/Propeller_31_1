"""GET/PUT /v1/models (docs/LLM_Gateway_API_Contract_V1.0.md §10)."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import JwtPrincipal, get_admin, get_admin_or_readonly
from app.db.session import get_db
from app.repositories.model_repository import ModelRepository
from app.schemas.common import GatewayError
from app.schemas.models import (
    ModelCapabilities,
    ModelListResponse,
    ModelOut,
    ModelUpdateRequest,
    NfrScores,
)
from app.services.audit_service import record_audit_event

router = APIRouter()


def _to_out(m) -> ModelOut:
    return ModelOut(
        model_id=m.model_id,
        provider=m.provider,
        family=m.family,
        display_name=m.display_name,
        provider_model_slug=m.provider_model_slug,
        status=m.status,
        cost_per_1k_input_tokens_usd=float(m.cost_per_1k_input_tokens),
        cost_per_1k_output_tokens_usd=float(m.cost_per_1k_output_tokens),
        typical_latency_ms=m.typical_latency_ms,
        context_window_tokens=m.context_window_tokens,
        capabilities=ModelCapabilities(
            streaming=m.supports_streaming,
            function_calling=m.supports_function_calling,
            vision=m.supports_vision,
        ),
        nfr_scores=NfrScores(
            latency=float(m.nfr_score_latency),
            cost=float(m.nfr_score_cost),
            accuracy=float(m.nfr_score_accuracy),
        ),
        updated_at=m.updated_at.isoformat().replace("+00:00", "Z"),
    )


@router.get("/models", response_model=ModelListResponse)
def list_models(
    db: Session = Depends(get_db),
    _principal: JwtPrincipal = Depends(get_admin_or_readonly),
):
    models = ModelRepository(db).list_all()
    return ModelListResponse(models=[_to_out(m) for m in models], total=len(models))


@router.put("/models/{model_id}", response_model=ModelOut)
def update_model(
    model_id: str,
    body: ModelUpdateRequest,
    db: Session = Depends(get_db),
    principal: JwtPrincipal = Depends(get_admin),
):
    repo = ModelRepository(db)
    model = repo.get(model_id)
    if model is None:
        raise GatewayError(404, "not_found", f"model_id '{model_id}' does not exist")

    previous_value = {
        "status": model.status,
        "cost_per_1k_input_tokens": float(model.cost_per_1k_input_tokens),
        "cost_per_1k_output_tokens": float(model.cost_per_1k_output_tokens),
        "nfr_score_latency": float(model.nfr_score_latency),
        "nfr_score_cost": float(model.nfr_score_cost),
        "nfr_score_accuracy": float(model.nfr_score_accuracy),
    }

    if body.status is not None:
        model.status = body.status
    if body.cost_per_1k_input_tokens_usd is not None:
        model.cost_per_1k_input_tokens = body.cost_per_1k_input_tokens_usd
    if body.cost_per_1k_output_tokens_usd is not None:
        model.cost_per_1k_output_tokens = body.cost_per_1k_output_tokens_usd
    if body.nfr_scores is not None:
        model.nfr_score_latency = body.nfr_scores.latency
        model.nfr_score_cost = body.nfr_scores.cost
        model.nfr_score_accuracy = body.nfr_scores.accuracy
    model.updated_at = datetime.now(timezone.utc)

    saved = repo.save(model)

    record_audit_event(
        db, event_type="model_updated", actor_user_id=principal.user_id, actor_role=principal.role,
        resource_type="model", resource_id=model_id, previous_value=previous_value,
        new_value=body.model_dump(exclude_none=True),
    )

    return _to_out(saved)
