"""FastAPI app — read-only API over the pipeline's output.

The pipeline itself runs as scheduled jobs (app/jobs/*); this API is for the
dashboard to browse reports, filings, and signals. Kept thin for the MVP.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException

from app.db import fetch_all, fetch_one

app = FastAPI(title="Signal10Q API", version="0.1.0")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/reports/latest")
def latest_report() -> dict:
    row = fetch_one("select report_date, markdown from daily_reports order by report_date desc limit 1")
    if row is None:
        raise HTTPException(status_code=404, detail="No reports yet")
    return {"report_date": str(row["report_date"]), "markdown": row["markdown"]}


@app.get("/reports/{report_date}")
def report_by_date(report_date: str) -> dict:
    row = fetch_one("select report_date, markdown from daily_reports where report_date = %s", (report_date,))
    if row is None:
        raise HTTPException(status_code=404, detail="Report not found")
    return {"report_date": str(row["report_date"]), "markdown": row["markdown"]}


@app.get("/companies/{ticker}/signals")
def company_signals(ticker: str, limit: int = 50) -> list[dict]:
    rows = fetch_all(
        """
        select s.headline, s.signal_type, s.importance, s.sentiment, s.score,
               f.form_type, f.filing_date, f.filing_url
          from extracted_signals s
          join filings f on f.id = s.filing_id
         where upper(s.ticker) = upper(%s)
         order by f.filing_date desc, s.score desc
         limit %s
        """,
        (ticker, limit),
    )
    return [{**r, "filing_date": str(r["filing_date"])} for r in rows]


@app.get("/runs")
def recent_runs(limit: int = 20) -> list[dict]:
    rows = fetch_all(
        """
        select job_name, run_date, status, filings_fetched, filings_extracted,
               filings_failed, started_at, finished_at, error_summary
          from job_runs
         order by started_at desc
         limit %s
        """,
        (limit,),
    )
    return [{**r, "run_date": str(r["run_date"])} for r in rows]
