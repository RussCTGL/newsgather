"""SEC URL construction + submissions-feed parsing (HTTP mocked)."""

from __future__ import annotations

import httpx

from app.services.sec_client import SECClient

_SUBMISSIONS = {
    "name": "Apple Inc.",
    "filings": {
        "recent": {
            "form": ["10-Q", "8-K", "4"],
            "accessionNumber": [
                "0000320193-24-000081",
                "0000320193-24-000070",
                "0000320193-24-000069",
            ],
            "filingDate": ["2024-08-02", "2024-07-01", "2024-06-30"],
            "primaryDocument": ["aapl-20240629.htm", "ea0001.htm", "form4.xml"],
        }
    },
}


def _mock_client() -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "data.sec.gov/submissions/CIK0000320193.json" in str(request.url)
        return httpx.Response(200, json=_SUBMISSIONS)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_cik_zero_padding():
    assert SECClient._cik10("320193") == "0000320193"
    assert SECClient._cik10("1045810") == "0001045810"


def test_recent_filings_filters_and_builds_urls():
    sec = SECClient(client=_mock_client())
    refs = sec.recent_filings(cik="320193", ticker="AAPL", form_types=["10-Q", "8-K"])

    # Form "4" is filtered out; the two wanted forms remain.
    assert [r.form_type for r in refs] == ["10-Q", "8-K"]

    q = refs[0]
    assert q.ticker == "AAPL"
    assert q.company_name == "Apple Inc."
    assert q.accession_number == "0000320193-24-000081"
    # Archives layout: .../data/<int cik>/<accession-nodash>/...
    assert q.filing_url == (
        "https://www.sec.gov/Archives/edgar/data/320193/"
        "000032019324000081/0000320193-24-000081-index.htm"
    )
    assert q.primary_document_url == (
        "https://www.sec.gov/Archives/edgar/data/320193/"
        "000032019324000081/aapl-20240629.htm"
    )


def test_recent_filings_empty_when_no_match():
    sec = SECClient(client=_mock_client())
    assert sec.recent_filings(cik="320193", ticker="AAPL", form_types=["10-K"]) == []
