"""Split cleaned filing text into named sections by form type.

MVP heuristic: regex-match the canonical "Item N." headings for 10-K/10-Q/8-K,
and a known heading set for S-1. Each section runs from its heading to the next
recognized heading. Good enough for first-pass extraction; embeddings/structure-
aware parsing can replace this later.
"""

from __future__ import annotations

import re

# Ordered (label, regex) pairs. Order matters only for display; matching is global.
_ITEM_PATTERNS_10K_10Q = [
    ("Item 1. Business", r"item\s+1\.\s+business"),
    ("Item 1A. Risk Factors", r"item\s+1a\.\s+risk\s+factors"),
    ("Item 2. Properties", r"item\s+2\.\s+properties"),
    ("Item 3. Legal Proceedings", r"item\s+3\.\s+legal\s+proceedings"),
    ("Item 7. MD&A", r"item\s+7\.\s+management.s\s+discussion"),
    ("Item 7A. Market Risk", r"item\s+7a\.\s+quantitative"),
    ("Item 2. MD&A (10-Q)", r"item\s+2\.\s+management.s\s+discussion"),
    ("Controls and Procedures", r"controls\s+and\s+procedures"),
]

_ITEM_PATTERNS_8K = [
    ("Item 1.01 Material Agreement", r"item\s+1\.01"),
    ("Item 2.02 Results of Operations", r"item\s+2\.02"),
    ("Item 2.05 Exit/Disposal Costs", r"item\s+2\.05"),
    ("Item 5.02 Officer/Director Change", r"item\s+5\.02"),
    ("Item 7.01 Regulation FD", r"item\s+7\.01"),
    ("Item 8.01 Other Events", r"item\s+8\.01"),
    ("Item 9.01 Exhibits", r"item\s+9\.01"),
]

_S1_PATTERNS = [
    ("Prospectus Summary", r"prospectus\s+summary"),
    ("Risk Factors", r"risk\s+factors"),
    ("Use of Proceeds", r"use\s+of\s+proceeds"),
    ("MD&A", r"management.s\s+discussion"),
    ("Business", r"\bbusiness\b"),
    ("Principal Stockholders", r"principal\s+stockholders"),
    ("Related Party Transactions", r"related\s+party\s+transactions"),
]


def _patterns_for(form_type: str) -> list[tuple[str, str]]:
    ft = form_type.upper()
    if ft.startswith("10-K") or ft.startswith("10-Q"):
        return _ITEM_PATTERNS_10K_10Q
    if ft.startswith("8-K"):
        return _ITEM_PATTERNS_8K
    if ft.startswith("S-1"):
        return _S1_PATTERNS
    return _ITEM_PATTERNS_10K_10Q


def extract_sections(text: str, form_type: str) -> dict[str, str]:
    """Return {section_name: section_text}.

    If no headings match (some filings are exhibit-only), returns the whole
    document under a single "Full Document" key so downstream steps still run.
    """
    patterns = _patterns_for(form_type)

    matches: list[tuple[int, str]] = []
    for label, pat in patterns:
        for m in re.finditer(pat, text, flags=re.IGNORECASE):
            matches.append((m.start(), label))

    if not matches:
        return {"Full Document": text}

    matches.sort()
    sections: dict[str, str] = {}
    for idx, (start, label) in enumerate(matches):
        end = matches[idx + 1][0] if idx + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        # Keep the longest body if a heading matched more than once.
        if label not in sections or len(body) > len(sections[label]):
            sections[label] = body
    return sections
