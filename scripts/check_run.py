"""Show pipeline status: recent runs, filing counts by status, today's signals.

Run anytime (including while a job is in progress): python scripts/check_run.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.db import fetch_all  # noqa: E402


def main() -> int:
    print("=== Recent runs ===")
    runs = fetch_all(
        """
        select job_name, status, filings_fetched, filings_parsed,
               filings_extracted, filings_failed, started_at, finished_at
          from job_runs
         order by started_at desc
         limit 5
        """
    )
    for r in runs:
        done = r["finished_at"] or "(running)"
        print(
            f"{r['job_name']:<22} {r['status']:<8} "
            f"fetched={r['filings_fetched']} parsed={r['filings_parsed']} "
            f"extracted={r['filings_extracted']} failed={r['filings_failed']} "
            f"finished={done}"
        )

    print("\n=== Filings by status ===")
    for r in fetch_all("select status, count(*) as n from filings group by status order by status"):
        print(f"{r['status']:<12} {r['n']}")

    print("\n=== Signals extracted ===")
    total = fetch_all("select count(*) as n from extracted_signals")[0]["n"]
    print(f"total signals: {total}")

    failed = fetch_all(
        "select ticker, form_type, left(error, 300) as err from filings where status = 'failed' limit 10"
    )
    if failed:
        print("\n=== Failed filings ===")
        for r in failed:
            print(f"{r['ticker']} {r['form_type']} :: {r['err']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
