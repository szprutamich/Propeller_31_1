"""
NFR header parser (docs/LLM_Gateway_API_Contract_V1.0.md §3; Implementation Guide §2.1.1).

Parses X-NFR-Latency, X-NFR-Cost, X-NFR-Accuracy, X-Model-Preference,
X-Context-Window, X-Stream-Required. Validates allowed values and applies
documented defaults (medium/medium/standard) for missing headers.
"""
from dataclasses import dataclass

from app.schemas.common import GatewayError

ALLOWED_LATENCY = {"low", "medium", "high"}
ALLOWED_COST = {"low", "medium", "high"}
ALLOWED_ACCURACY = {"standard", "high", "critical"}
ALLOWED_CONTEXT_WINDOW = {"4k", "8k", "16k", "32k", "128k"}


@dataclass
class NfrRequirements:
    latency: str = "medium"
    cost: str = "medium"
    accuracy: str = "standard"
    model_preference: str | None = None
    context_window: str | None = None
    stream_required: bool = False


def parse_nfr_headers(headers) -> NfrRequirements:
    latency = headers.get("x-nfr-latency", "medium").lower()
    cost = headers.get("x-nfr-cost", "medium").lower()
    accuracy = headers.get("x-nfr-accuracy", "standard").lower()
    model_preference = headers.get("x-model-preference")
    context_window = headers.get("x-context-window")
    stream_required_raw = headers.get("x-stream-required")

    if latency not in ALLOWED_LATENCY:
        raise GatewayError(400, "invalid_nfr_header", f"X-NFR-Latency must be one of {sorted(ALLOWED_LATENCY)}")
    if cost not in ALLOWED_COST:
        raise GatewayError(400, "invalid_nfr_header", f"X-NFR-Cost must be one of {sorted(ALLOWED_COST)}")
    if accuracy not in ALLOWED_ACCURACY:
        raise GatewayError(400, "invalid_nfr_header", f"X-NFR-Accuracy must be one of {sorted(ALLOWED_ACCURACY)}")
    if context_window is not None and context_window.lower() not in ALLOWED_CONTEXT_WINDOW:
        raise GatewayError(400, "invalid_nfr_header", f"X-Context-Window must be one of {sorted(ALLOWED_CONTEXT_WINDOW)}")

    stream_required = str(stream_required_raw).lower() == "true" if stream_required_raw is not None else False

    return NfrRequirements(
        latency=latency,
        cost=cost,
        accuracy=accuracy,
        model_preference=model_preference,
        context_window=context_window.lower() if context_window else None,
        stream_required=stream_required,
    )
