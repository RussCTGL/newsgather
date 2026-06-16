"""Markdown report generation (filing briefs + daily intelligence brief).

Pure formatting over already-extracted/scored data — no LLM calls, no I/O — so
it is fast, deterministic, and easy to unit-test. Every report ends with the
mandatory research disclaimer.
"""

from __future__ import annotations

from app.models import FilingExtraction, MaterialEvent

DISCLAIMER = (
    "This report is for informational and research purposes only and does not "
    "constitute financial advice."
)


def _rating_from_score(score: float) -> str:
    if score >= 8:
        return "High"
    if score >= 5:
        return "Medium"
    return "Low"


def filing_brief(extraction: FilingExtraction, scored: list[tuple[MaterialEvent, float]]) -> str:
    top_score = scored[0][1] if scored else 0.0
    lines: list[str] = [
        f"# Filing Brief: {extraction.company} ({extraction.ticker})",
        "",
        f"**Filing Type:** {extraction.form_type}  ",
        f"**Filing Date:** {extraction.filing_date}  ",
        f"**Source:** {extraction.source_url}  ",
        f"**Signal Rating:** {_rating_from_score(top_score)}  ",
        f"**Overall Tone:** {extraction.management_tone.tone.title()}  ",
        "",
        "## Executive Summary",
        "",
        extraction.summary or "_No summary extracted._",
        "",
        "## Key Signals",
        "",
    ]

    if not scored:
        lines.append("_No material events extracted._")
    for i, (event, score) in enumerate(scored, start=1):
        lines += [
            f"### {i}. {event.event_type or 'Signal'} ({event.importance.title()}, score {score})",
            "",
            f"**Sentiment:** {event.sentiment.title()}  ",
            f"**Section:** {event.section or 'n/a'}  ",
            f"**Interpretation:** {event.description}",
            "",
            f"> {event.evidence}" if event.evidence else "",
            "",
        ]

    if extraction.watch_items:
        lines += ["## Watch Items", ""]
        lines += [f"- {item}" for item in extraction.watch_items]
        lines.append("")

    lines += ["## Research Disclaimer", "", DISCLAIMER, ""]
    return "\n".join(lines)


def daily_report(report_date: str, ranked: list[dict]) -> str:
    """Build the daily brief from ranked signal rows.

    Each row: {ticker, company, form_type, headline, signal_type, importance,
    tone, score, source_url}.
    """
    lines: list[str] = [
        "# Daily SEC & Earnings Intelligence Brief",
        "",
        f"**Date:** {report_date}  ",
        "**Coverage:** AI, Semiconductors, Cloud, Big Tech  ",
        "",
        "## Executive Summary",
        "",
    ]

    if not ranked:
        lines += [
            "No material filings detected today.",
            "",
            "## Disclaimer",
            "",
            DISCLAIMER,
            "",
        ]
        return "\n".join(lines)

    top = ranked[0]
    lines += [
        f"{len(ranked)} material signal(s) detected. Highest-priority: "
        f"{top['company']} ({top['ticker']}) — {top['headline']}.",
        "",
        "## Top Filing Signals",
        "",
    ]

    # Group signals by filing (source_url) so a multi-signal filing shows its
    # headline once, with each signal type listed underneath. `ranked` is already
    # ordered by score desc, so first-seen order preserves the ranking.
    groups: dict[str, list[dict]] = {}
    order: list[str] = []
    for row in ranked:
        key = row["source_url"]
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(row)

    for i, key in enumerate(order, start=1):
        rows = groups[key]
        head = rows[0]
        lines += [
            f"### {i}. {head['company']} ({head['ticker']}) — {head['headline']}",
            "",
            f"**Filing:** {head['form_type']}  ",
            f"**Source:** {head['source_url']}",
            "",
            "**Signals:**",
        ]
        for r in rows:
            lines.append(f"- {r['signal_type']} ({r['importance'].title()} importance, {r['tone'].title()} tone)")
        lines.append("")

    lines += ["## Company Watchlist", "", "| Ticker | Filing | Signal | Importance | Tone |", "|---|---|---|---|---|"]
    for row in ranked:
        lines.append(
            f"| {row['ticker']} | {row['form_type']} | {row['signal_type']} "
            f"| {row['importance'].title()} | {row['tone'].title()} |"
        )

    lines += ["", "## Disclaimer", "", DISCLAIMER, ""]
    return "\n".join(lines)
