"""Materiality scoring."""

from __future__ import annotations

from app.models import FilingExtraction, MaterialEvent
from app.services.signal_scorer import score_event, score_extraction


def test_high_priority_keyword_boosts_score():
    plain = MaterialEvent(description="Routine update to product line.", importance="low")
    severe = MaterialEvent(
        description="Auditor raised going concern doubt.",
        evidence="substantial doubt about its ability to continue as a going concern",
        importance="high",
    )
    assert score_event(severe, "8-K") > score_event(plain, "8-K")


def test_form_weight_orders_8k_above_def14a():
    ev = MaterialEvent(description="x", importance="medium")
    assert score_event(ev, "8-K") > score_event(ev, "DEF 14A")


def test_numeric_movement_adds_weight():
    with_num = MaterialEvent(description="Gross margin fell to 42%.", importance="medium")
    without = MaterialEvent(description="Gross margin declined.", importance="medium")
    assert score_event(with_num, "10-Q") > score_event(without, "10-Q")


def test_score_extraction_sorts_descending():
    extraction = FilingExtraction(
        form_type="8-K",
        material_events=[
            MaterialEvent(description="minor", importance="low"),
            MaterialEvent(description="CFO resignation announced", importance="high"),
        ],
    )
    scored = score_extraction(extraction)
    assert [s for _, s in scored] == sorted((s for _, s in scored), reverse=True)
    assert "resignation" in scored[0][0].description
