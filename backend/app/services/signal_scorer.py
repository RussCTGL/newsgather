"""Materiality scoring for extracted signals.

Combines deterministic weights (filing type, section, high-priority keywords,
numeric movement, novelty) with the LLM's own importance judgment. Output is a
single numeric score per material event, used to rank signals in the daily report.
"""

from __future__ import annotations

import re

from app.models import FilingExtraction, MaterialEvent

_FORM_WEIGHT = {
    "8-K": 4.0,
    "10-Q": 3.0,
    "10-K": 3.0,
    "S-1": 2.5,
    "DEF 14A": 1.5,
    "13F": 2.0,
    "FORM 4": 2.0,
}

_IMPORTANCE_WEIGHT = {"high": 4.0, "medium": 2.0, "low": 1.0}

# High-priority phrases (CLAUDE.md): any hit is a strong materiality signal.
_HIGH_PRIORITY = [
    "bankruptcy", "going concern", "sec investigation", "doj investigation",
    "restatement", "material weakness", "ceo resignation", "cfo resignation",
    "guidance withdrawn", "major customer loss", "export restriction",
    "supply constraint", "margin compression", "large impairment",
    "debt covenant breach", "liquidity concern",
]

_NUMERIC_RE = re.compile(r"\b\d+(?:\.\d+)?\s?%|\$\s?\d")


def _form_weight(form_type: str) -> float:
    return _FORM_WEIGHT.get(form_type.upper(), 2.0)


def _keyword_weight(event: MaterialEvent) -> float:
    blob = f"{event.description} {event.evidence}".lower()
    return sum(3.0 for kw in _HIGH_PRIORITY if kw in blob)


def _numeric_weight(event: MaterialEvent) -> float:
    return 1.0 if _NUMERIC_RE.search(f"{event.description} {event.evidence}") else 0.0


def score_event(event: MaterialEvent, form_type: str) -> float:
    score = _form_weight(form_type)
    score += _IMPORTANCE_WEIGHT.get(event.importance, 1.0)
    score += _keyword_weight(event)
    score += _numeric_weight(event)
    return round(score, 2)


def score_extraction(extraction: FilingExtraction) -> list[tuple[MaterialEvent, float]]:
    """Score every material event in a filing, highest first."""
    scored = [(ev, score_event(ev, extraction.form_type)) for ev in extraction.material_events]
    scored.sort(key=lambda pair: pair[1], reverse=True)
    return scored
