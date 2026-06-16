"""job_runs lifecycle helper — one row per unattended run, for observability.

Usage:
    with RunTracker("collect_filings") as run:
        ...
        run.filings_fetched += 1
        ...
    # On exit: status is set to success/partial/no_op (or failed on exception),
    # finished_at is stamped, and the row is updated.
"""

from __future__ import annotations

import datetime as dt
import logging
from types import TracebackType

from app.db import execute

logger = logging.getLogger(__name__)


class RunTracker:
    def __init__(self, job_name: str) -> None:
        self.job_name = job_name
        self.run_date = dt.date.today()
        self.id: str | None = None
        self.filings_fetched = 0
        self.filings_parsed = 0
        self.filings_extracted = 0
        self.filings_failed = 0
        self.no_op = False

    def __enter__(self) -> "RunTracker":
        row = execute(
            """
            insert into job_runs (job_name, run_date, status)
            values (%s, %s, 'running')
            returning id
            """,
            (self.job_name, self.run_date),
        )
        self.id = str(row["id"]) if row else None
        logger.info("Started run %s (%s)", self.job_name, self.id)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> bool:
        if exc is not None:
            status, summary = "failed", f"{exc_type.__name__}: {exc}" if exc_type else str(exc)
            logger.exception("Run %s failed", self.job_name)
        elif self.no_op:
            status, summary = "no_op", None
        elif self.filings_failed > 0:
            status, summary = "partial", f"{self.filings_failed} filing(s) failed"
        else:
            status, summary = "success", None

        execute(
            """
            update job_runs
               set finished_at = now(),
                   status = %s,
                   filings_fetched = %s,
                   filings_parsed = %s,
                   filings_extracted = %s,
                   filings_failed = %s,
                   error_summary = %s
             where id = %s
            """,
            (
                status,
                self.filings_fetched,
                self.filings_parsed,
                self.filings_extracted,
                self.filings_failed,
                summary,
                self.id,
            ),
        )
        logger.info("Finished run %s: %s", self.job_name, status)
        # Do not suppress exceptions — the scheduler should see a non-zero exit.
        return False
