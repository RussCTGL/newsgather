"""Preflight smoke test — verify external dependencies before a live run.

Checks, in order:
  1. Database reachable and schema applied (all expected tables present).
  2. Anthropic API key valid (one tiny request on the configured model).
  3. SEC EDGAR reachable (fetch a known company's submissions feed).

Exits non-zero if any check fails. Run: python scripts/smoke_test.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.config import get_settings  # noqa: E402

_EXPECTED_TABLES = {
    "companies", "filings", "filing_sections",
    "extracted_signals", "daily_reports", "job_runs",
}


def _ok(msg: str) -> None:
    print(f"  [PASS] {msg}")


def _fail(msg: str) -> None:
    print(f"  [FAIL] {msg}")


def check_database() -> bool:
    print("Database:")
    settings = get_settings()
    if not settings.database_url:
        _fail("DATABASE_URL not set")
        return False
    try:
        import psycopg

        with psycopg.connect(settings.database_url) as conn, conn.cursor() as cur:
            cur.execute(
                "select table_name from information_schema.tables where table_schema = 'public'"
            )
            present = {row[0] for row in cur.fetchall()}
    except Exception as exc:  # noqa: BLE001
        _fail(f"connection error: {exc}")
        return False

    missing = _EXPECTED_TABLES - present
    if missing:
        _fail(f"missing tables: {sorted(missing)} — run scripts/apply_schema.py")
        return False
    _ok("connected; all expected tables present")
    return True


def check_anthropic() -> bool:
    print("Anthropic:")
    settings = get_settings()
    if not settings.anthropic_api_key:
        _fail("ANTHROPIC_API_KEY not set")
        return False
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        resp = client.messages.create(
            model=settings.llm_model,
            max_tokens=8,
            messages=[{"role": "user", "content": "Reply with the word OK."}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text")
    except Exception as exc:  # noqa: BLE001
        _fail(f"API error ({settings.llm_model}): {exc}")
        return False
    _ok(f"model {settings.llm_model} responded: {text.strip()!r}")
    return True


def check_sec() -> bool:
    print("SEC EDGAR:")
    settings = get_settings()
    if "your-email@example.com" in settings.sec_user_agent:
        _fail("SEC_USER_AGENT still has the placeholder email — set a real contact")
        return False
    try:
        from app.services.sec_client import SECClient

        sec = SECClient()
        refs = sec.recent_filings(cik="320193", ticker="AAPL", form_types=["10-K", "10-Q"], limit=5)
        sec.close()
    except Exception as exc:  # noqa: BLE001
        _fail(f"request error: {exc}")
        return False
    _ok(f"fetched {len(refs)} recent AAPL filing(s)")
    return True


def main() -> int:
    results = [check_database(), check_anthropic(), check_sec()]
    print()
    if all(results):
        print("All checks passed — ready for a live run.")
        return 0
    print("Some checks failed — fix the above before running the pipeline.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
