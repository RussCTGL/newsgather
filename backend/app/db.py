"""Thin Postgres helpers built on psycopg 3.

Intentionally minimal — small functions over an ORM, per the project guidelines.
Every helper opens a short-lived connection; for the daily batch jobs this is
simpler and safe. Swap in a connection pool if request volume grows.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from app.config import get_settings

logger = logging.getLogger(__name__)


@contextmanager
def get_conn() -> Iterator[psycopg.Connection]:
    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not configured")
    conn = psycopg.connect(settings.database_url, row_factory=dict_row)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def fetch_all(sql: str, params: tuple[Any, ...] | dict[str, Any] | None = None) -> list[dict]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def fetch_one(sql: str, params: tuple[Any, ...] | dict[str, Any] | None = None) -> dict | None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def execute(sql: str, params: tuple[Any, ...] | dict[str, Any] | None = None) -> dict | None:
    """Execute a write; returns the RETURNING row if the query has one."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        if cur.description is not None:
            return cur.fetchone()
        return None
