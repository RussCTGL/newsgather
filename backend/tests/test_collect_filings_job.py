"""Integration tests for the collect_filings job (DB + services faked)."""

from __future__ import annotations

import app.jobs.collect_filings as collect
from app.models import FilingExtraction, MaterialEvent
from app.services.sec_client import FilingRef

_HTML = (
    "<html><body><p>Item 1A. Risk Factors</p>"
    "<p>Supply chain constraints could materially affect results in the period.</p>"
    "</body></html>"
)


def _ref(ticker: str, accession: str, form: str = "8-K") -> FilingRef:
    return FilingRef(
        cik="0000000001", ticker=ticker, company_name=ticker,
        form_type=form, filing_date="2026-06-15", accession_number=accession,
        filing_url=f"https://sec.gov/{accession}-index.htm",
        primary_document_url=f"https://sec.gov/{accession}.htm",
    )


class FakeSEC:
    def __init__(self, by_ticker: dict[str, list[FilingRef]]) -> None:
        self._by_ticker = by_ticker
        self.closed = False

    def recent_filings(self, *, cik, ticker, form_types, limit=20):
        return self._by_ticker.get(ticker, [])

    def fetch_document(self, url):
        return _HTML

    def close(self):
        self.closed = True


class FakeExtractor:
    def __init__(self, fail_for: set[str] | None = None) -> None:
        self._fail_for = fail_for or set()

    def extract(self, *, ticker, company, form_type, filing_date, source_url, sections):
        if ticker in self._fail_for:
            raise ValueError("simulated extraction failure")
        return FilingExtraction(
            company=company, ticker=ticker, form_type=form_type, filing_date=filing_date,
            headline=f"{ticker} guidance update", source_url=source_url,
            material_events=[MaterialEvent(event_type="guidance", description="Raised guidance.", importance="high")],
        )


def _wire(monkeypatch, sec: FakeSEC, extractor: FakeExtractor) -> list[str]:
    alerts: list[str] = []
    monkeypatch.setattr(collect, "SECClient", lambda *a, **k: sec)
    monkeypatch.setattr(collect, "LLMExtractor", lambda *a, **k: extractor)
    monkeypatch.setattr(collect, "send_alert", lambda msg: alerts.append(msg))
    return alerts


def test_happy_path_collects_extracts_and_succeeds(fake_db, monkeypatch):
    fake_db.seed_company("NVDA", "NVIDIA")
    fake_db.seed_company("AMD", "AMD")
    sec = FakeSEC({"NVDA": [_ref("NVDA", "a-1"), _ref("NVDA", "a-2")], "AMD": [_ref("AMD", "b-1")]})
    _wire(monkeypatch, sec, FakeExtractor())

    rc = collect.main()

    assert rc == 0
    assert len(fake_db.filings) == 3
    assert all(f["status"] == "extracted" for f in fake_db.filings)
    assert len(fake_db.signals) == 3
    run = fake_db.latest_run()
    assert run["status"] == "success"
    assert run["filings_fetched"] == 3
    assert run["filings_extracted"] == 3
    assert sec.closed is True


def test_rerun_is_idempotent(fake_db, monkeypatch):
    fake_db.seed_company("NVDA", "NVIDIA")
    sec = FakeSEC({"NVDA": [_ref("NVDA", "a-1")]})
    _wire(monkeypatch, sec, FakeExtractor())

    assert collect.main() == 0
    assert collect.main() == 0  # second run: same filings returned by SEC

    assert len(fake_db.filings) == 1          # no duplicate
    assert len(fake_db.signals) == 1          # not re-extracted
    second = fake_db.latest_run()
    assert second["filings_fetched"] == 0     # nothing new
    assert second["status"] == "no_op"


def test_failure_is_isolated_and_marked_partial(fake_db, monkeypatch):
    fake_db.seed_company("NVDA", "NVIDIA")
    fake_db.seed_company("AMD", "AMD")
    sec = FakeSEC({"NVDA": [_ref("NVDA", "a-1")], "AMD": [_ref("AMD", "b-1")]})
    alerts = _wire(monkeypatch, sec, FakeExtractor(fail_for={"AMD"}))

    rc = collect.main()

    assert rc == 0  # the run completes despite a per-filing failure
    statuses = {f["ticker"]: f["status"] for f in fake_db.filings}
    assert statuses["NVDA"] == "extracted"
    assert statuses["AMD"] == "failed"
    failed = next(f for f in fake_db.filings if f["ticker"] == "AMD")
    assert "simulated extraction failure" in failed["error"]
    run = fake_db.latest_run()
    assert run["status"] == "partial"
    assert run["filings_failed"] == 1
    assert alerts and "failed" in alerts[0]


def test_quiet_day_is_no_op(fake_db, monkeypatch):
    fake_db.seed_company("NVDA", "NVIDIA")
    sec = FakeSEC({"NVDA": []})  # no filings today
    _wire(monkeypatch, sec, FakeExtractor())

    assert collect.main() == 0
    assert fake_db.filings == []
    assert fake_db.latest_run()["status"] == "no_op"
