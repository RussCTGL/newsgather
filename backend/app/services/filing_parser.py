"""Convert SEC filing HTML into clean text while preserving headings."""

from __future__ import annotations

import re
import warnings

from bs4 import BeautifulSoup
from bs4 import XMLParsedAsHTMLWarning

# Some SEC primary documents are XML; parsing them as HTML still yields clean
# text, so silence the (benign) warning to keep unattended job logs readable.
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

_WS_RE = re.compile(r"[ \t]+")
_BLANKLINES_RE = re.compile(r"\n{3,}")


def html_to_text(html: str) -> str:
    """Strip markup, drop scripts/styles, and normalize whitespace.

    Block-level tags become newlines so section headings stay on their own line,
    which the section extractor relies on.
    """
    soup = BeautifulSoup(html, "lxml")

    for tag in soup(["script", "style", "head", "title"]):
        tag.decompose()

    # Force block elements onto their own lines before extracting text.
    for tag in soup.find_all(["br", "p", "div", "tr", "li", "h1", "h2", "h3", "h4"]):
        tag.append("\n")

    text = soup.get_text()
    text = text.replace("\xa0", " ")
    lines = [_WS_RE.sub(" ", line).strip() for line in text.splitlines()]
    text = "\n".join(line for line in lines if line)
    return _BLANKLINES_RE.sub("\n\n", text).strip()
