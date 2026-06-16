"""Markdown report generation + mandatory disclaimer."""

from __future__ import annotations

from app.models import FilingExtraction, MaterialEvent
from app.services.report_generator import (
    DISCLAIMER,
    daily_report,
    daily_report_html,
    daily_report_text,
    filing_brief,
)
from app.services.signal_scorer import score_extraction

_SAMPLE = [
    {
        "ticker": "SMCI", "company": "Super Micro", "form_type": "8-K",
        "headline": "Closes $1.5B convertible offering", "signal_type": "Capital raise",
        "importance": "high", "tone": "neutral", "score": 9.0, "source_url": "https://sec.gov/smci",
    },
    {
        "ticker": "SMCI", "company": "Super Micro", "form_type": "8-K",
        "headline": "Closes $1.5B convertible offering", "signal_type": "Material contract",
        "importance": "medium", "tone": "neutral", "score": 8.0, "source_url": "https://sec.gov/smci",
    },
]


def test_filing_brief_includes_disclaimer_and_signals():
    extraction = FilingExtraction(
        company="NVIDIA",
        ticker="NVDA",
        form_type="8-K",
        summary="Raised guidance on data center demand.",
        material_events=[
            MaterialEvent(
                event_type="guidance",
                description="Raised Q4 revenue guidance.",
                evidence="we now expect revenue of $37B",
                importance="high",
                sentiment="bullish",
            )
        ],
        watch_items=["Next earnings date"],
    )
    md = filing_brief(extraction, score_extraction(extraction))
    assert "# Filing Brief: NVIDIA (NVDA)" in md
    assert "Raised Q4 revenue guidance." in md
    assert "Next earnings date" in md
    assert DISCLAIMER in md


def test_daily_report_empty_is_clean_no_op_message():
    md = daily_report("2026-06-15", [])
    assert "No material filings detected today." in md
    assert DISCLAIMER in md


def test_daily_report_ranks_and_tabulates():
    ranked = [
        {
            "ticker": "NVDA", "company": "NVIDIA", "form_type": "8-K",
            "headline": "Raised guidance", "signal_type": "guidance",
            "importance": "high", "tone": "bullish", "score": 9.0,
            "source_url": "https://sec.gov/x",
        },
        {
            "ticker": "AMD", "company": "AMD", "form_type": "10-Q",
            "headline": "Margin pressure", "signal_type": "financial",
            "importance": "medium", "tone": "bearish", "score": 6.0,
            "source_url": "https://sec.gov/y",
        },
    ]
    md = daily_report("2026-06-15", ranked)
    assert "Daily SEC & Earnings Intelligence Brief" in md
    assert "| NVDA | 8-K | guidance | High | Bullish |" in md
    assert md.index("NVIDIA") < md.index("AMD")  # highest score first
    assert DISCLAIMER in md


def test_html_email_has_no_raw_markdown_and_links_filing():
    html = daily_report_html("2026-06-15", _SAMPLE)
    # No raw markdown syntax leaking into the email.
    for sym in ("##", "**", "|---|", "- Capital raise"):
        assert sym not in html
    assert "<h1" in html and "Signal10Q Daily Brief" in html
    assert 'href="https://sec.gov/smci"' in html       # clickable filing link
    assert "Closes $1.5B convertible offering" in html  # headline present
    assert "Capital raise" in html and "Material contract" in html
    assert DISCLAIMER in html


def test_text_email_is_clean_plaintext():
    text = daily_report_text("2026-06-15", _SAMPLE)
    for sym in ("#", "*", "|", "<"):
        assert sym not in text
    assert "SIGNAL10Q DAILY BRIEF" in text
    assert "Capital raise [High, Neutral]" in text
    assert DISCLAIMER in text


def test_daily_report_groups_multiple_signals_per_filing():
    url = "https://sec.gov/smci-8k"
    ranked = [
        {
            "ticker": "SMCI", "company": "Super Micro", "form_type": "8-K",
            "headline": "Closes $1.5B convertible offering", "signal_type": "Capital raise",
            "importance": "high", "tone": "neutral", "score": 9.0, "source_url": url,
        },
        {
            "ticker": "SMCI", "company": "Super Micro", "form_type": "8-K",
            "headline": "Closes $1.5B convertible offering", "signal_type": "Material contract",
            "importance": "medium", "tone": "neutral", "score": 8.0, "source_url": url,
        },
    ]
    md = daily_report("2026-06-15", ranked)
    # Headline appears once as a section header (grouped), not repeated per signal.
    assert md.count("### 1. Super Micro (SMCI)") == 1
    assert "### 2." not in md  # only one filing group
    # Both signal types listed as bullets under the single filing.
    assert "- Capital raise (High importance, Neutral tone)" in md
    assert "- Material contract (Medium importance, Neutral tone)" in md
