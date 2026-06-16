"""Daily report generation job.

Selects the day's top-scored signals, renders the markdown brief, upserts it into
daily_reports (idempotent on report_date), and optionally emails it. A day with no
new signals completes cleanly as a no-op (no error, no empty email).

Run: python -m app.jobs.generate_daily_report   (from backend/)
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import sys

from app.config import get_settings
from app.db import execute, fetch_all
from app.jobs.run_tracker import RunTracker
from app.services.email_sender import send_alert, send_email
from app.services.report_generator import daily_report

logger = logging.getLogger(__name__)

_TOP_N = 15


def _todays_ranked_signals(report_date: dt.date) -> list[dict]:
    rows = fetch_all(
        """
        select s.ticker, s.headline, s.signal_type, s.importance, s.score,
               s.json_payload, f.form_type, f.filing_url as source_url, c.name as company
          from extracted_signals s
          join filings f on f.id = s.filing_id
          join companies c on c.id = f.company_id
         where f.filing_date = %s
         order by s.score desc
         limit %s
        """,
        (report_date, _TOP_N),
    )
    ranked: list[dict] = []
    for r in rows:
        payload = r["json_payload"] or {}
        if isinstance(payload, str):
            payload = json.loads(payload)
        ranked.append(
            {
                "ticker": r["ticker"],
                "company": r["company"],
                "form_type": r["form_type"],
                "headline": r["headline"],
                "signal_type": r["signal_type"],
                "importance": r["importance"] or "low",
                "tone": payload.get("sentiment", "neutral"),
                "score": float(r["score"] or 0),
                "source_url": r["source_url"],
            }
        )
    return ranked


def main() -> int:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    report_date = dt.date.today()

    try:
        with RunTracker("generate_daily_report") as tracker:
            ranked = _todays_ranked_signals(report_date)
            if not ranked:
                logger.info("No signals for %s — no report generated (no-op).", report_date)
                tracker.no_op = True
                return 0

            markdown = daily_report(str(report_date), ranked)
            execute(
                """
                insert into daily_reports (report_date, markdown, json_payload)
                values (%s, %s, %s)
                on conflict (report_date)
                do update set markdown = excluded.markdown,
                              json_payload = excluded.json_payload
                """,
                (report_date, markdown, json.dumps({"signals": ranked})),
            )
            tracker.filings_extracted = len(ranked)
            send_email(f"Signal10Q Daily Brief — {report_date}", markdown)
            logger.info("Generated daily report for %s (%d signals).", report_date, len(ranked))
    except Exception as exc:  # noqa: BLE001
        send_alert(f"generate_daily_report crashed: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
