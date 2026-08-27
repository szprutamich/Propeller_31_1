"""
Unit tests: NFR header parsing (app/services/nfr_parser.py).
Covers the Cost/Token/Latency/Accuracy NFR contract (API Contract Sec 3).
"""
import pytest

from app.schemas.common import GatewayError
from app.services.nfr_parser import parse_nfr_headers


def test_defaults_when_no_headers_present():
    nfr = parse_nfr_headers({})
    assert nfr.latency == "medium"
    assert nfr.cost == "medium"
    assert nfr.accuracy == "standard"
    assert nfr.model_preference is None
    assert nfr.stream_required is False


def test_parses_all_supplied_headers():
    nfr = parse_nfr_headers({
        "x-nfr-latency": "low",
        "x-nfr-cost": "high",
        "x-nfr-accuracy": "critical",
        "x-model-preference": "mistral-small",
        "x-context-window": "32K",
        "x-stream-required": "true",
    })
    assert nfr.latency == "low"
    assert nfr.cost == "high"
    assert nfr.accuracy == "critical"
    assert nfr.model_preference == "mistral-small"
    assert nfr.context_window == "32k"
    assert nfr.stream_required is True


@pytest.mark.parametrize("header,value", [
    ("x-nfr-latency", "ultra-fast"),
    ("x-nfr-cost", "free"),
    ("x-nfr-accuracy", "perfect"),
    ("x-context-window", "1m"),
])
def test_invalid_header_value_raises_400(header, value):
    with pytest.raises(GatewayError) as exc_info:
        parse_nfr_headers({header: value})
    assert exc_info.value.status_code == 400
    assert exc_info.value.code == "invalid_nfr_header"


def test_stream_required_false_when_absent():
    nfr = parse_nfr_headers({"x-nfr-latency": "high"})
    assert nfr.stream_required is False


def test_case_insensitive_values():
    nfr = parse_nfr_headers({"x-nfr-latency": "LOW", "x-nfr-cost": "High", "x-nfr-accuracy": "STANDARD"})
    assert nfr.latency == "low"
    assert nfr.cost == "high"
    assert nfr.accuracy == "standard"
