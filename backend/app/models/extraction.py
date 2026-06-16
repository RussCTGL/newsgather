"""Pydantic models for LLM structured extraction.

These mirror the JSON schema in CLAUDE.md and serve double duty:
1. As the schema passed to Claude via structured outputs (messages.parse).
2. As the validation layer for every LLM response (guideline: never silently
   accept malformed output).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Importance = Literal["low", "medium", "high"]
Sentiment = Literal["bullish", "bearish", "neutral", "mixed"]
Severity = Literal["low", "medium", "high"]
Confidence = Literal["low", "medium", "high"]
TimeHorizon = Literal["short_term", "medium_term", "long_term", "unknown"]
ChangeDirection = Literal["up", "down", "unchanged", "unknown"]
Tone = Literal["confident", "cautious", "defensive", "neutral", "mixed"]


class MaterialEvent(BaseModel):
    event_type: str = ""
    description: str = ""
    evidence: str = ""
    section: str = ""
    importance: Importance = "low"
    sentiment: Sentiment = "neutral"
    affected_metrics: list[str] = Field(default_factory=list)
    affected_segments: list[str] = Field(default_factory=list)
    time_horizon: TimeHorizon = "unknown"


class RiskFactor(BaseModel):
    risk: str = ""
    is_new_or_changed: bool = False
    evidence: str = ""
    section: str = ""
    severity: Severity = "low"


class FinancialSignal(BaseModel):
    metric: str = ""
    value: str = ""
    period: str = ""
    change_direction: ChangeDirection = "unknown"
    interpretation: str = ""
    evidence: str = ""


class ManagementTone(BaseModel):
    tone: Tone = "neutral"
    reason: str = ""
    evidence: str = ""


class FilingExtraction(BaseModel):
    company: str = ""
    ticker: str = ""
    form_type: str = ""
    filing_date: str = ""
    headline: str = ""
    summary: str = ""
    material_events: list[MaterialEvent] = Field(default_factory=list)
    risk_factors: list[RiskFactor] = Field(default_factory=list)
    financial_signals: list[FinancialSignal] = Field(default_factory=list)
    management_tone: ManagementTone = Field(default_factory=ManagementTone)
    watch_items: list[str] = Field(default_factory=list)
    confidence: Confidence = "low"
    source_url: str = ""
