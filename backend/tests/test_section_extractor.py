"""Section splitting by form type."""

from __future__ import annotations

from app.services.section_extractor import extract_sections

_10Q = """\
Item 1. Business
We design and sell consumer electronics.

Item 1A. Risk Factors
Supply chain constraints could materially affect results.

Item 2. Management's Discussion and Analysis
Revenue grew 8% year over year.
"""


def test_extracts_named_sections():
    sections = extract_sections(_10Q, "10-Q")
    assert "Item 1A. Risk Factors" in sections
    assert "Supply chain constraints" in sections["Item 1A. Risk Factors"]
    # The risk-factors section should stop before the MD&A heading.
    assert "Revenue grew" not in sections["Item 1A. Risk Factors"]


def test_8k_items():
    text = "Item 2.02 Results of Operations and Financial Condition\nWe reported record revenue."
    sections = extract_sections(text, "8-K")
    assert any("Results of Operations" in name for name in sections)


def test_falls_back_to_full_document_when_no_headings():
    text = "This exhibit contains a press release with no item headings."
    sections = extract_sections(text, "10-K")
    assert list(sections) == ["Full Document"]
    assert sections["Full Document"] == text
