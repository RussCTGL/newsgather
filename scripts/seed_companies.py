"""Seed the companies table from scripts/watchlist.csv.

CIKs are authoritative-resolved from SEC's official ticker->CIK mapping
(https://www.sec.gov/files/company_tickers.json) rather than trusting the CSV,
so the watchlist only needs ticker + sector. The CSV's cik column is a fallback
used only if a ticker is missing from the SEC map.

Run: python scripts/seed_companies.py   (from repo root, with backend on PYTHONPATH)
"""

from __future__ import annotations

import csv
import logging
import sys
from pathlib import Path

# Make `app` importable when run from the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import httpx  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import execute  # noqa: E402

logging.basicConfig(level="INFO", format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

_CSV = Path(__file__).resolve().parent / "watchlist.csv"
_TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"


def _load_ticker_to_cik() -> dict[str, str]:
    settings = get_settings()
    resp = httpx.get(_TICKER_MAP_URL, headers={"User-Agent": settings.sec_user_agent}, timeout=30.0)
    resp.raise_for_status()
    data = resp.json()
    return {row["ticker"].upper(): str(row["cik_str"]) for row in data.values()}


def main() -> int:
    ticker_to_cik = _load_ticker_to_cik()

    with _CSV.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    seeded = 0
    for row in rows:
        ticker = row["ticker"].strip().upper()
        cik = ticker_to_cik.get(ticker, row.get("cik", "").strip())
        if not cik:
            logger.warning("No CIK for %s — skipping", ticker)
            continue
        execute(
            """
            insert into companies (ticker, cik, name, sector)
            values (%s, %s, %s, %s)
            on conflict (ticker) do update
              set cik = excluded.cik, name = excluded.name, sector = excluded.sector
            """,
            (ticker, cik, row["name"].strip(), row.get("sector", "").strip()),
        )
        seeded += 1
        logger.info("Seeded %s (CIK %s)", ticker, cik)

    logger.info("Seeded %d companies.", seeded)
    return 0


if __name__ == "__main__":
    sys.exit(main())
