"""Section-level change detection."""

from __future__ import annotations

from app.services.change_detector import diff_section, diff_sections

_SHARED = "This is an unchanged paragraph that exceeds the forty character minimum length."
_OLD_ONLY = "A prior-period risk about interest rates that has since been removed entirely."
_NEW_ONLY = "A newly added risk concerning export restrictions on advanced semiconductors."


def test_identical_sections_have_zero_change():
    diff = diff_section("Risk Factors", _SHARED, _SHARED)
    assert diff.change_ratio == 0.0
    assert diff.added == []
    assert diff.removed == []


def test_detects_added_and_removed_paragraphs():
    current = f"{_SHARED}\n\n{_NEW_ONLY}"
    previous = f"{_SHARED}\n\n{_OLD_ONLY}"
    diff = diff_section("Risk Factors", current, previous)
    assert _NEW_ONLY in diff.added
    assert _OLD_ONLY in diff.removed
    assert diff.change_ratio > 0


def test_diff_sections_restricted_to_only_list():
    current = {"Risk Factors": _NEW_ONLY, "MD&A": _SHARED}
    previous = {"Risk Factors": _OLD_ONLY, "MD&A": _SHARED}
    diffs = diff_sections(current, previous, only=["Risk Factors"])
    assert [d.section_name for d in diffs] == ["Risk Factors"]
