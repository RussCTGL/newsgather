"""SEC EDGAR client.

Respects SEC fair-access rules: descriptive User-Agent, <=10 req/sec rate limit,
and reuse of a single HTTP client. Uses the EDGAR submissions JSON feed
(https://data.sec.gov/submissions/CIK##########.json) to list recent filings
per company, then resolves document URLs from the standard Archives layout.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config import get_settings

logger = logging.getLogger(__name__)

SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik10}.json"
ARCHIVES_BASE = "https://www.sec.gov/Archives/edgar/data"
_MIN_INTERVAL = 0.12  # ~8 req/sec, comfortably under SEC's 10/sec cap


@dataclass
class FilingRef:
    cik: str
    ticker: str
    company_name: str
    form_type: str
    filing_date: str  # YYYY-MM-DD
    accession_number: str  # dashed form, e.g. 0000320193-24-000123
    filing_url: str  # filing index page
    primary_document_url: str


class _RateLimiter:
    """Process-wide minimum interval between SEC requests."""

    def __init__(self, min_interval: float) -> None:
        self._min_interval = min_interval
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self) -> None:
        with self._lock:
            elapsed = time.monotonic() - self._last
            if elapsed < self._min_interval:
                time.sleep(self._min_interval - elapsed)
            self._last = time.monotonic()


_limiter = _RateLimiter(_MIN_INTERVAL)


class SECClient:
    def __init__(self, client: httpx.Client | None = None) -> None:
        settings = get_settings()
        self._client = client or httpx.Client(
            headers={"User-Agent": settings.sec_user_agent, "Accept-Encoding": "gzip, deflate"},
            timeout=30.0,
        )

    @retry(
        retry=retry_if_exception_type((httpx.TransportError, httpx.HTTPStatusError)),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        stop=stop_after_attempt(4),
        reraise=True,
    )
    def _get(self, url: str) -> httpx.Response:
        _limiter.wait()
        resp = self._client.get(url)
        resp.raise_for_status()
        return resp

    @staticmethod
    def _cik10(cik: str) -> str:
        return str(int(cik)).zfill(10)

    def recent_filings(
        self, cik: str, ticker: str, form_types: list[str], limit: int = 20
    ) -> list[FilingRef]:
        """Return the most recent filings for a company, newest first.

        Only `limit` recent filings from the submissions feed are scanned;
        callers should dedupe by accession_number against the DB (idempotency).
        """
        cik10 = self._cik10(cik)
        data = self._get(SUBMISSIONS_URL.format(cik10=cik10)).json()
        company_name = data.get("name", "")
        recent = data.get("filings", {}).get("recent", {})

        forms = recent.get("form", [])
        accns = recent.get("accessionNumber", [])
        dates = recent.get("filingDate", [])
        primary_docs = recent.get("primaryDocument", [])

        wanted = set(form_types)
        out: list[FilingRef] = []
        for i, form in enumerate(forms[:limit]):
            if form not in wanted:
                continue
            accession = accns[i]
            accession_nodash = accession.replace("-", "")
            folder = f"{ARCHIVES_BASE}/{int(cik)}/{accession_nodash}"
            primary = primary_docs[i] if i < len(primary_docs) else ""
            out.append(
                FilingRef(
                    cik=cik10,
                    ticker=ticker,
                    company_name=company_name,
                    form_type=form,
                    filing_date=dates[i],
                    accession_number=accession,
                    filing_url=f"{folder}/{accession}-index.htm",
                    primary_document_url=f"{folder}/{primary}" if primary else folder,
                )
            )
        return out

    def fetch_document(self, url: str) -> str:
        """Download a filing document (HTML/text). Returns the raw body."""
        return self._get(url).text

    def close(self) -> None:
        self._client.close()
