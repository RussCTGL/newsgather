"""Export a stored daily report to reports/daily/<date>.md for easy viewing.

Usage:
  python scripts/export_report.py            # latest report
  python scripts/export_report.py 2026-06-15 # a specific date
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.db import fetch_one  # noqa: E402

_OUT_DIR = Path(__file__).resolve().parent.parent / "reports" / "daily"


def main() -> int:
    if len(sys.argv) > 1:
        row = fetch_one(
            "select report_date, markdown from daily_reports where report_date = %s",
            (sys.argv[1],),
        )
    else:
        row = fetch_one("select report_date, markdown from daily_reports order by report_date desc limit 1")

    if row is None:
        print("No report found.")
        return 1

    _OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = _OUT_DIR / f"{row['report_date']}.md"
    out.write_text(row["markdown"], encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
