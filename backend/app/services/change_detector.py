"""Section-level change detection vs. the prior filing of the same form type.

MVP implementation: paragraph-level diff using difflib. Surfaces added and
removed paragraphs and a coarse change ratio. Embedding-based semantic diffing
is a later upgrade (see CLAUDE.md → Change Detection).
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field


@dataclass
class SectionDiff:
    section_name: str
    change_ratio: float  # 0.0 (identical) .. 1.0 (completely different)
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in text.split("\n\n") if len(p.strip()) > 40]


def diff_section(name: str, current: str, previous: str) -> SectionDiff:
    cur = _paragraphs(current)
    prev = _paragraphs(previous)
    matcher = difflib.SequenceMatcher(a=prev, b=cur, autojunk=False)
    ratio = 1.0 - matcher.ratio()

    added: list[str] = []
    removed: list[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag in ("replace", "insert"):
            added.extend(cur[j1:j2])
        if tag in ("replace", "delete"):
            removed.extend(prev[i1:i2])
    return SectionDiff(section_name=name, change_ratio=round(ratio, 3), added=added, removed=removed)


def diff_sections(
    current: dict[str, str], previous: dict[str, str], only: list[str] | None = None
) -> list[SectionDiff]:
    """Diff matching sections present in both filings.

    `only` optionally restricts to sections of interest (e.g. Risk Factors, MD&A).
    """
    names = set(current) & set(previous)
    if only:
        names &= set(only)
    return [diff_section(n, current[n], previous[n]) for n in sorted(names)]
