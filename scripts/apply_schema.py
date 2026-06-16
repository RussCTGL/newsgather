"""Apply db/schema.sql to the configured DATABASE_URL (no psql required).

Splits the schema on ';' and runs each statement. The schema uses only simple
DDL (create extension/table/index) with no dollar-quoted functions, so a naive
split is safe here.

Run: python scripts/apply_schema.py   (from repo root)
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import psycopg  # noqa: E402

from app.config import get_settings  # noqa: E402

logging.basicConfig(level="INFO", format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

_SCHEMA = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def main() -> int:
    settings = get_settings()
    if not settings.database_url:
        logger.error("DATABASE_URL is not set (configure .env)")
        return 1

    sql = _SCHEMA.read_text(encoding="utf-8")
    # Strip line comments first — the schema has comments containing ';', which
    # would otherwise break the naive split. (No string literals contain '--'.)
    cleaned_lines = []
    for line in sql.splitlines():
        idx = line.find("--")
        cleaned_lines.append(line if idx == -1 else line[:idx])
    cleaned = "\n".join(cleaned_lines)
    statements = [s.strip() for s in cleaned.split(";") if s.strip()]

    with psycopg.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            for stmt in statements:
                cur.execute(stmt)
        conn.commit()

    logger.info("Applied %d statements from %s", len(statements), _SCHEMA.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
