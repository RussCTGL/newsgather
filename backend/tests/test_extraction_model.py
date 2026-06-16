"""LLM output schema validation (the JSON validation gate)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.models import FilingExtraction


def test_minimal_payload_applies_defaults():
    extraction = FilingExtraction.model_validate({"ticker": "NVDA", "form_type": "10-Q"})
    assert extraction.ticker == "NVDA"
    assert extraction.confidence == "low"
    assert extraction.material_events == []
    assert extraction.management_tone.tone == "neutral"


def test_rejects_invalid_enum():
    with pytest.raises(ValidationError):
        FilingExtraction.model_validate(
            {"material_events": [{"description": "x", "importance": "catastrophic"}]}
        )


def test_roundtrips_full_payload():
    payload = {
        "company": "NVIDIA",
        "ticker": "NVDA",
        "form_type": "8-K",
        "material_events": [
            {
                "event_type": "guidance",
                "description": "Raised Q4 revenue guidance.",
                "importance": "high",
                "sentiment": "bullish",
                "affected_metrics": ["revenue"],
                "time_horizon": "short_term",
            }
        ],
        "confidence": "high",
    }
    extraction = FilingExtraction.model_validate(payload)
    assert extraction.material_events[0].sentiment == "bullish"
    assert extraction.material_events[0].affected_metrics == ["revenue"]
