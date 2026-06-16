"""Daily collection + extraction job.

Pipeline per run:
  1. For each watchlist company, list recent filings from SEC EDGAR.
  2. Insert new filings (dedup on accession_number — idempotent re-runs).
  3. For each `new` filing: download, parse, section-split, LLM-extract, score,
     persist signals, advance status. Failures are isolated per filing.

Run: python -m app.jobs.collect_filings   (from backend/)
Exits non-zero on a hard failure so the scheduler marks the run red.
"""

from __future__ import annotations

import json
import logging
import sys

from app.config import get_settings
from app.db import execute, fetch_all
from app.jobs.run_tracker import RunTracker
from app.services.email_sender import send_alert
from app.services.filing_parser import html_to_text
from app.services.llm_extractor import LLMExtractor
from app.services.sec_client import SECClient
from app.services.section_extractor import extract_sections
from app.services.signal_scorer import score_extraction

logger = logging.getLogger(__name__)


def _collect_new_filings(sec: SECClient, tracker: RunTracker) -> None:
    settings = get_settings()
    companies = fetch_all("select id, ticker, cik, name from companies order by ticker")
    if not companies:
        logger.warning("No companies in watchlist — run scripts/seed_companies.py first")

    for company in companies:
        try:
            refs = sec.recent_filings(
                cik=company["cik"],
                ticker=company["ticker"],
                form_types=settings.form_types,
                limit=20,
            )
        except Exception:  # noqa: BLE001 — isolate per-company failures
            logger.exception("Failed to list filings for %s", company["ticker"])
            tracker.filings_failed += 1
            continue

        for ref in refs:
            # ON CONFLICT DO NOTHING makes re-runs idempotent (no duplicate filings).
            row = execute(
                """
                insert into filings
                  (company_id, ticker, cik, form_type, filing_date,
                   accession_number, filing_url, primary_document_url, status)
                values (%s, %s, %s, %s, %s, %s, %s, %s, 'new')
                on conflict (accession_number) do nothing
                returning id
                """,
                (
                    company["id"], ref.ticker, ref.cik, ref.form_type, ref.filing_date,
                    ref.accession_number, ref.filing_url, ref.primary_document_url,
                ),
            )
            if row is not None:
                tracker.filings_fetched += 1


def _process_new_filings(sec: SECClient, extractor: LLMExtractor, tracker: RunTracker) -> None:
    settings = get_settings()
    pending = fetch_all(
        """
        select f.id, f.ticker, f.cik, f.form_type, f.filing_date,
               f.primary_document_url, f.filing_url, c.name as company
          from filings f
          join companies c on c.id = f.company_id
         where f.status = 'new'
         order by f.filing_date desc
         limit %s
        """,
        (settings.max_filings_per_run,),
    )

    for filing in pending:
        try:
            html = sec.fetch_document(filing["primary_document_url"])
            text = html_to_text(html)
            sections = extract_sections(text, filing["form_type"])
            execute(
                "update filings set raw_text = %s, status = 'parsed', updated_at = now() where id = %s",
                (text, filing["id"]),
            )
            tracker.filings_parsed += 1

            extraction = extractor.extract(
                ticker=filing["ticker"],
                company=filing["company"],
                form_type=filing["form_type"],
                filing_date=str(filing["filing_date"]),
                source_url=filing["filing_url"],
                sections=sections,
            )

            scored = score_extraction(extraction)
            # Replace any prior signals for this filing so re-extraction is idempotent.
            execute("delete from extracted_signals where filing_id = %s", (filing["id"],))
            for event, score in scored:
                execute(
                    """
                    insert into extracted_signals
                      (filing_id, ticker, signal_type, headline, description, evidence,
                       section_name, importance, sentiment, confidence, score, json_payload)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        filing["id"], extraction.ticker, event.event_type or "signal",
                        extraction.headline or event.event_type or "signal",
                        event.description, event.evidence, event.section,
                        event.importance, event.sentiment, extraction.confidence, score,
                        json.dumps(event.model_dump()),
                    ),
                )

            execute(
                "update filings set status = 'extracted', error = null, updated_at = now() where id = %s",
                (filing["id"],),
            )
            tracker.filings_extracted += 1
            logger.info("Extracted %s %s (%d signals)", filing["ticker"], filing["form_type"], len(scored))

        except Exception as exc:  # noqa: BLE001 — isolate per-filing failures
            logger.exception("Failed to process filing %s", filing["id"])
            tracker.filings_failed += 1
            execute(
                "update filings set status = 'failed', error = %s, updated_at = now() where id = %s",
                (str(exc)[:1000], filing["id"]),
            )


def main() -> int:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    sec = SECClient()
    extractor = LLMExtractor()
    try:
        with RunTracker("collect_filings") as tracker:
            _collect_new_filings(sec, tracker)
            _process_new_filings(sec, extractor, tracker)
            if tracker.filings_fetched == 0 and tracker.filings_extracted == 0:
                tracker.no_op = True  # quiet day — success, not error
            if tracker.filings_failed:
                send_alert(f"collect_filings: {tracker.filings_failed} filing(s) failed today.")
    except Exception as exc:  # noqa: BLE001
        send_alert(f"collect_filings crashed: {exc}")
        return 1
    finally:
        sec.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
