"""HTML-to-text cleaning."""

from __future__ import annotations

from app.services.filing_parser import html_to_text


def test_strips_scripts_and_styles():
    html = "<html><head><style>p{color:red}</style></head><body><script>x=1</script><p>Hello</p></body></html>"
    out = html_to_text(html)
    assert "Hello" in out
    assert "color:red" not in out
    assert "x=1" not in out


def test_collapses_whitespace_and_nbsp():
    html = "<p>Item&nbsp;1A.&nbsp;&nbsp;&nbsp;Risk    Factors</p>"
    out = html_to_text(html)
    assert out == "Item 1A. Risk Factors"


def test_block_tags_become_separate_lines():
    html = "<div>Heading</div><div>Body paragraph</div>"
    lines = html_to_text(html).splitlines()
    assert lines == ["Heading", "Body paragraph"]
