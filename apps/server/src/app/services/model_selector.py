"""
Model Selection Engine (docs/LLM_Gateway_8Hour_Hackathon_Plan_V2.0.plan.md Sprint 1;
Implementation Guide §2.1.2; API Contract §5 `selected_reason: nfr_weighted_score`).

Weighted scoring: score = latency*w_latency + cost*w_cost + accuracy*w_accuracy,
default weights 0.30 / 0.40 / 0.30 (configurable via routing_config.scoring_weights).

NFR requirement strings ("low"/"medium"/"high") are converted into a target score
on the same 0-1 scale used by the model registry's `nfr_score_*` fields, then the
model whose profile is closest to (and does not fall below) the requirement wins.
"""
from dataclasses import dataclass

from app.services.nfr_parser import NfrRequirements

NFR_LEVEL_TO_TARGET = {
    "low": 0.35,
    "medium": 0.65,
    "high": 0.90,
    "standard": 0.55,
    "critical": 0.95,
}

# `X-NFR-Latency`/`X-NFR-Cost` describe the *outcome* the caller wants (e.g.
# "low" latency, "low" cost), but `ModelRegistry.nfr_score_latency` /
# `nfr_score_cost` are "goodness" scores on a 0-1 scale where HIGHER = faster
# / cheaper (mirrors `nfr_score_accuracy`, where higher is always better).
# So "X-NFR-Latency: low" must target a HIGH nfr_score_latency (a fast
# model), and "high" targets a LOW score (tolerant of a slow model) --
# i.e. inverted relative to NFR_LEVEL_TO_TARGET. Accuracy needs no inversion:
# "critical" directly means "target a high nfr_score_accuracy".
# Verified against docs/LLM_Gateway_8Hour_Hackathon_Plan_V2.0.plan.md demo
# examples: X-NFR-Latency/Cost: low -> selects the fast/cheap model (Mistral);
# X-NFR-Latency/Cost: high + X-NFR-Accuracy: critical -> selects the
# accurate/expensive model (Gemma).
_INVERTED_LEVEL_TO_TARGET = {
    "low": 0.90,
    "medium": 0.65,
    "high": 0.35,
}

DEFAULT_WEIGHTS = {"latency": 0.30, "cost": 0.40, "accuracy": 0.30}


@dataclass
class ScoredModel:
    model_id: str
    score: float
    provider: str
    family: str


def _target(level: str) -> float:
    return NFR_LEVEL_TO_TARGET.get(level, 0.5)


def _inverted_target(level: str) -> float:
    return _INVERTED_LEVEL_TO_TARGET.get(level, 0.5)


def score_model(model, nfr: NfrRequirements, weights: dict | None = None) -> float:
    weights = weights or DEFAULT_WEIGHTS
    latency_target = _inverted_target(nfr.latency)
    cost_target = _inverted_target(nfr.cost)
    accuracy_target = _target(nfr.accuracy)

    latency_component = 1 - abs(float(model.nfr_score_latency) - latency_target)
    cost_component = 1 - abs(float(model.nfr_score_cost) - cost_target)
    accuracy_component = 1 - abs(float(model.nfr_score_accuracy) - accuracy_target)

    return (
        latency_component * weights.get("latency", DEFAULT_WEIGHTS["latency"])
        + cost_component * weights.get("cost", DEFAULT_WEIGHTS["cost"])
        + accuracy_component * weights.get("accuracy", DEFAULT_WEIGHTS["accuracy"])
    )


def select_model(models: list, nfr: NfrRequirements, weights: dict | None = None) -> tuple[object, str]:
    """
    Returns (chosen_model_row, selected_reason).

    - If X-Model-Preference is set and matches an active model, honour it
      (`selected_reason = model_preference`).
    - Otherwise pick the highest-scoring active model (`selected_reason = nfr_weighted_score`).
    """
    active_models = [m for m in models if m.status == "active"]
    if not active_models:
        raise ValueError("No active models available for selection")

    if nfr.model_preference:
        preferred = next((m for m in active_models if m.model_id == nfr.model_preference), None)
        if preferred is not None:
            return preferred, "model_preference"

    scored = sorted(
        active_models,
        key=lambda m: score_model(m, nfr, weights),
        reverse=True,
    )
    return scored[0], "nfr_weighted_score"


def rank_models(models: list, nfr: NfrRequirements, weights: dict | None = None) -> list:
    """Full ranking, best first -- used to build the failover chain."""
    active_models = [m for m in models if m.status == "active"]
    return sorted(active_models, key=lambda m: score_model(m, nfr, weights), reverse=True)
