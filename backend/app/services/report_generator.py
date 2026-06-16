"""Report rendering.

Three output formats from the same ranked-signal data:
  - daily_report()       -> Markdown   (stored in DB, dashboard, file export)
  - daily_report_html()  -> clean HTML (email body — renders nicely in Gmail)
  - daily_report_text()  -> plain text (email fallback; no markdown symbols)

filing_brief() renders a single-filing Markdown brief.
Every report ends with the mandatory research disclaimer.
"""

from __future__ import annotations

import html

from app.models import FilingExtraction, MaterialEvent

DISCLAIMER = (
    "This report is for informational and research purposes only and does not "
    "constitute financial advice."
)

_IMPORTANCE_COLOR = {"high": "#c0392b", "medium": "#b8860b", "low": "#888888"}


def _rating_from_score(score: float) -> str:
    if score >= 8:
        return "High"
    if score >= 5:
        return "Medium"
    return "Low"


def _group_by_filing(ranked: list[dict]) -> list[tuple[dict, list[dict]]]:
    """Group ranked signals by filing (source_url), preserving rank order."""
    groups: dict[str, list[dict]] = {}
    order: list[str] = []
    for row in ranked:
        key = row["source_url"]
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(row)
    return [(groups[k][0], groups[k]) for k in order]


def _summary_line(ranked: list[dict]) -> str:
    top = ranked[0]
    return (
        f"{len(ranked)} material signal(s) detected. "
        f"Highest-priority: {top['company']} ({top['ticker']}) — {top['headline']}."
    )


# --------------------------------------------------------------------------- #
# Markdown (storage / dashboard / file export)
# --------------------------------------------------------------------------- #
def daily_report(report_date: str, ranked: list[dict]) -> str:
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
        lines += ["No material filings detected today.", "", "## Disclaimer", "", DISCLAIMER, ""]
        return "\n".join(lines)

    lines += [_summary_line(ranked), "", "## Top Filing Signals", ""]
    for i, (head, rows) in enumerate(_group_by_filing(ranked), start=1):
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


# --------------------------------------------------------------------------- #
# HTML (email body)
# --------------------------------------------------------------------------- #
def daily_report_html(report_date: str, ranked: list[dict]) -> str:
    font = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
    head = (
        f'<div style="font-family:{font};max-width:640px;margin:0 auto;color:#1a1a1a;line-height:1.5;">'
        f'<h1 style="font-size:20px;margin:0 0 2px;">Signal10Q Daily Brief</h1>'
        f'<div style="color:#777;font-size:13px;margin-bottom:18px;">'
        f"{html.escape(report_date)} &middot; AI, Semiconductors, Cloud, Big Tech</div>"
    )
    if not ranked:
        return (
            head
            + '<p style="font-size:14px;">No material filings detected today.</p>'
            + _html_footer()
        )

    body = f'<p style="font-size:14px;margin:0 0 18px;">{html.escape(_summary_line(ranked))}</p>'
    for hd, rows in _group_by_filing(ranked):
        bullets = ""
        for r in rows:
            color = _IMPORTANCE_COLOR.get(r["importance"], "#888888")
            badge = (
                f'<span style="color:{color};font-weight:600;">{html.escape(r["importance"].title())}</span>'
            )
            bullets += (
                f'<li style="margin-bottom:4px;">{html.escape(r["signal_type"])} '
                f'&middot; {badge} &middot; {html.escape(r["tone"].title())}</li>'
            )
        body += (
            '<div style="border-top:1px solid #e8e8e8;padding:14px 0;">'
            f'<div style="font-size:12px;color:#999;letter-spacing:.03em;">'
            f'{html.escape(hd["ticker"])} &middot; {html.escape(hd["form_type"])}</div>'
            f'<div style="font-size:15px;font-weight:600;margin:3px 0 8px;">{html.escape(hd["headline"])}</div>'
            f'<ul style="margin:0 0 8px;padding-left:18px;font-size:14px;">{bullets}</ul>'
            f'<a href="{html.escape(hd["source_url"])}" style="font-size:12px;color:#2563eb;text-decoration:none;">'
            "View filing &rarr;</a></div>"
        )
    return head + body + _html_footer()


def _html_footer() -> str:
    return (
        '<div style="border-top:1px solid #e8e8e8;margin-top:18px;padding-top:12px;'
        f'color:#aaa;font-size:11px;">{html.escape(DISCLAIMER)}</div></div>'
    )


# --------------------------------------------------------------------------- #
# Plain text (email fallback)
# --------------------------------------------------------------------------- #
def daily_report_text(report_date: str, ranked: list[dict]) -> str:
    lines = [f"SIGNAL10Q DAILY BRIEF — {report_date}", "AI, Semiconductors, Cloud, Big Tech", ""]
    if not ranked:
        lines += ["No material filings detected today.", "", DISCLAIMER]
        return "\n".join(lines)

    lines += [_summary_line(ranked), ""]
    for i, (hd, rows) in enumerate(_group_by_filing(ranked), start=1):
        lines.append(f"{i}. {hd['company']} ({hd['ticker']}) · {hd['form_type']}")
        lines.append(f"   {hd['headline']}")
        for r in rows:
            lines.append(f"   - {r['signal_type']} [{r['importance'].title()}, {r['tone'].title()}]")
        lines.append(f"   {hd['source_url']}")
        lines.append("")
    lines += ["—", DISCLAIMER]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Single-filing brief (Markdown)
# --------------------------------------------------------------------------- #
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
