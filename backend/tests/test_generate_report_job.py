"""Integration tests for the generate_daily_report job (DB + email faked)."""

from __future__ import annotations

import datetime as dt

import app.jobs.generate_daily_report as report


def _seed_filing(fake_db, company, *, form_type="8-K", filing_date=None):
    fid = fake_db._next_id()
    fake_db.filings.append({
        "id": fid, "company_id": company["id"], "ticker": company["ticker"],
        "cik": company["cik"], "form_type": form_type,
        "filing_date": filing_date or dt.date.today(),
        "accession_number": fid, "filing_url": f"https://sec.gov/{fid}",
        "primary_document_url": f"https://sec.gov/{fid}.htm", "status": "extracted",
    })
    return fid


def _seed_signal(fake_db, filing_id, ticker, *, headline, score, sentiment="bullish"):
    fake_db.signals.append({
        "filing_id": filing_id, "ticker": ticker, "signal_type": "guidance",
        "headline": headline, "description": "d", "evidence": "e",
        "section_name": "Item 2.02", "importance": "high", "sentiment": sentiment,
        "confidence": "high", "score": score, "json_payload": {"sentiment": sentiment},
    })


def _wire(monkeypatch):
    sent, alerts = [], []
    monkeypatch.setattr(report, "send_email", lambda subj, body, html_body=None: sent.append((subj, body)))
    monkeypatch.setattr(report, "send_alert", lambda msg: alerts.append(msg))
    return sent, alerts


def test_generates_and_persists_report(fake_db, monkeypatch):
    nvda = fake_db.seed_company("NVDA", "NVIDIA")
    fid = _seed_filing(fake_db, nvda)
    _seed_signal(fake_db, fid, "NVDA", headline="Raised guidance", score=9.0)
    sent, _ = _wire(monkeypatch)

    rc = report.main()

    assert rc == 0
    today = dt.date.today()
    assert today in fake_db.daily_reports
    md = fake_db.daily_reports[today]["markdown"]
    assert "NVIDIA" in md and "Raised guidance" in md
    assert "does not constitute financial advice" in md
    assert fake_db.latest_run()["status"] == "success"
    assert fake_db.latest_run()["filings_extracted"] == 1
    assert len(sent) == 1


def test_rerun_upserts_single_report(fake_db, monkeypatch):
    nvda = fake_db.seed_company("NVDA", "NVIDIA")
    fid = _seed_filing(fake_db, nvda)
    _seed_signal(fake_db, fid, "NVDA", headline="Raised guidance", score=9.0)
    _wire(monkeypatch)

    assert report.main() == 0
    assert report.main() == 0

    assert len(fake_db.daily_reports) == 1  # upsert on report_date, not duplicate


def test_quiet_day_no_report_no_email(fake_db, monkeypatch):
    fake_db.seed_company("NVDA", "NVIDIA")  # company but no signals today
    sent, _ = _wire(monkeypatch)

    rc = report.main()

    assert rc == 0
    assert fake_db.daily_reports == {}
    assert sent == []
    assert fake_db.latest_run()["status"] == "no_op"
