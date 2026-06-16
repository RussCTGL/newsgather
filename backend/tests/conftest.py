"""Shared fixtures: an in-memory fake of the app.db layer for job integration tests.

The jobs talk to Postgres only through app.db.execute / fetch_all, so FakeDB
dispatches on the SQL text and keeps tables as lists of dicts. This lets the
integration tests exercise the real orchestration (RunTracker lifecycle,
idempotency, failure isolation, no-op handling) without a live database.
"""

from __future__ import annotations

import pytest


class FakeDB:
    def __init__(self) -> None:
        self.companies: list[dict] = []
        self.filings: list[dict] = []
        self.signals: list[dict] = []
        self.daily_reports: dict = {}
        self.job_runs: list[dict] = []
        self._id = 0

    def _next_id(self) -> str:
        self._id += 1
        return f"id-{self._id}"

    def seed_company(self, ticker: str, name: str, cik: str = "1") -> dict:
        row = {"id": self._next_id(), "ticker": ticker, "cik": cik, "name": name}
        self.companies.append(row)
        return row

    @staticmethod
    def _norm(sql: str) -> str:
        return " ".join(sql.lower().split())

    def execute(self, sql: str, params=None):
        s = self._norm(sql)
        p = params or ()

        if "insert into job_runs" in s:
            row = {"id": self._next_id(), "job_name": p[0], "run_date": p[1], "status": "running"}
            self.job_runs.append(row)
            return {"id": row["id"]}

        if "update job_runs" in s:
            for r in self.job_runs:
                if r["id"] == p[-1]:
                    r.update(
                        status=p[0], filings_fetched=p[1], filings_parsed=p[2],
                        filings_extracted=p[3], filings_failed=p[4], error_summary=p[5],
                    )
            return None

        if "insert into filings" in s:
            accession = p[5]
            if any(f["accession_number"] == accession for f in self.filings):
                return None  # ON CONFLICT (accession_number) DO NOTHING
            row = {
                "id": self._next_id(), "company_id": p[0], "ticker": p[1], "cik": p[2],
                "form_type": p[3], "filing_date": p[4], "accession_number": accession,
                "filing_url": p[6], "primary_document_url": p[7],
                "status": "new", "raw_text": None, "error": None,
            }
            self.filings.append(row)
            return {"id": row["id"]}

        if "update filings set raw_text" in s:
            self._update_filing(p[1], raw_text=p[0], status="parsed")
            return None
        if "update filings set status = 'extracted'" in s:
            self._update_filing(p[0], status="extracted", error=None)
            return None
        if "update filings set status = 'failed'" in s:
            self._update_filing(p[1], status="failed", error=p[0])
            return None
        if "update filings set status = 'reported'" in s:
            for f in self.filings:
                if f["status"] == "extracted":
                    f["status"] = "reported"
            return None

        if "delete from extracted_signals where filing_id" in s:
            self.signals = [sig for sig in self.signals if sig["filing_id"] != p[0]]
            return None

        if "insert into extracted_signals" in s:
            keys = [
                "filing_id", "ticker", "signal_type", "headline", "description", "evidence",
                "section_name", "importance", "sentiment", "confidence", "score", "json_payload",
            ]
            self.signals.append(dict(zip(keys, p)))
            return None

        if "insert into daily_reports" in s:
            self.daily_reports[p[0]] = {"report_date": p[0], "markdown": p[1], "json_payload": p[2]}
            return None

        raise AssertionError(f"FakeDB.execute: unhandled SQL: {s}")

    def _update_filing(self, fid, **kw) -> None:
        for f in self.filings:
            if f["id"] == fid:
                f.update(kw)

    def fetch_all(self, sql: str, params=None):
        s = self._norm(sql)
        p = params or ()

        if "from companies order by ticker" in s:
            return [dict(c) for c in sorted(self.companies, key=lambda c: c["ticker"])]

        if "from filings f" in s and "status = 'new'" in s:
            limit = p[0] if p else 10_000
            new = sorted(
                (f for f in self.filings if f["status"] == "new"),
                key=lambda f: f["filing_date"], reverse=True,
            )[:limit]
            out = []
            for f in new:
                company = next((c for c in self.companies if c["id"] == f["company_id"]), {})
                out.append({
                    "id": f["id"], "ticker": f["ticker"], "cik": f["cik"],
                    "form_type": f["form_type"], "filing_date": f["filing_date"],
                    "primary_document_url": f["primary_document_url"],
                    "filing_url": f["filing_url"], "company": company.get("name", ""),
                })
            return out

        if "from extracted_signals s" in s:
            limit = p[0] if p else 100
            rows = []
            for sig in self.signals:
                f = next((x for x in self.filings if x["id"] == sig["filing_id"]), None)
                if not f or f["status"] != "extracted":
                    continue
                company = next((c for c in self.companies if c["id"] == f["company_id"]), {})
                rows.append({
                    "ticker": sig["ticker"], "headline": sig["headline"],
                    "signal_type": sig["signal_type"], "importance": sig["importance"],
                    "score": sig["score"], "json_payload": sig["json_payload"],
                    "form_type": f["form_type"], "source_url": f["filing_url"],
                    "company": company.get("name", ""),
                })
            rows.sort(key=lambda r: r["score"], reverse=True)
            return rows[:limit]

        raise AssertionError(f"FakeDB.fetch_all: unhandled SQL: {s}")

    def fetch_one(self, sql: str, params=None):
        return None

    # Convenience accessors for assertions
    def latest_run(self) -> dict:
        return self.job_runs[-1]


@pytest.fixture
def fake_db(monkeypatch) -> FakeDB:
    """Patch every module-bound reference to the db helpers with a FakeDB."""
    db = FakeDB()
    import app.db as appdb
    import app.jobs.collect_filings as collect
    import app.jobs.generate_daily_report as report
    import app.jobs.run_tracker as tracker

    for mod in (appdb, collect, report, tracker):
        if hasattr(mod, "execute"):
            monkeypatch.setattr(mod, "execute", db.execute, raising=False)
        if hasattr(mod, "fetch_all"):
            monkeypatch.setattr(mod, "fetch_all", db.fetch_all, raising=False)
        if hasattr(mod, "fetch_one"):
            monkeypatch.setattr(mod, "fetch_one", db.fetch_one, raising=False)
    return db
