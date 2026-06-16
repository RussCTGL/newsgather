# Signal10Q — Autonomous SEC Filing Intelligence Agent

An autonomous financial **research assistant** that monitors SEC filings, extracts
material business/financial/risk signals with LLM-based structured extraction,
compares disclosures against prior filings, scores materiality, and generates
citation-backed analyst-style daily briefs.

> **Not investment advice.** Every report is for informational and research
> purposes only. See `CLAUDE.md` for the full product spec and compliance rules.

## Architecture

```
Scheduler (GitHub Actions cron, daily)
   ↓
SEC collector  →  filings (dedup on accession_number)
   ↓
filing parser  →  clean text
   ↓
section extractor  →  Risk Factors / MD&A / 8-K items
   ↓
LLM structured extraction (Claude, validated against Pydantic schema)
   ↓
signal scoring  →  materiality score per event
   ↓
daily report generator (markdown, upserted by date)
   ↓
email / dashboard / archive
```

The pipeline is built to run **unattended daily**: idempotent re-runs, incremental
fetching, per-filing failure isolation, loud alerts, and a `job_runs` audit table.
See `CLAUDE.md → Automation & Daily Run Design`.

## Tech stack

- **Backend:** Python 3.12, FastAPI, psycopg 3
- **LLM:** Anthropic Claude (`claude-opus-4-8` by default) via structured outputs
- **DB:** Postgres / Supabase (`db/schema.sql`)
- **Data source:** SEC EDGAR submissions feed
- **Scheduler:** GitHub Actions cron (`.github/workflows/daily.yml`)
- **Email:** Resend (optional)

## Layout

```
backend/app/
  config.py          # env-driven settings
  db.py              # psycopg helpers
  models/            # Pydantic extraction schema (== LLM output schema)
  services/          # sec_client, filing_parser, section_extractor,
                     # llm_extractor, change_detector, signal_scorer,
                     # report_generator, email_sender
  jobs/              # collect_filings, generate_daily_report, run_tracker
  prompts/           # filing_extraction.txt, daily_report.txt
  main.py            # read-only FastAPI for the dashboard
db/schema.sql        # companies, filings, filing_sections,
                     # extracted_signals, daily_reports, job_runs
scripts/             # seed_companies.py (+ watchlist.csv)
```

## Run locally

```bash
# 1. Configure
cp .env.example .env          # fill in DATABASE_URL, ANTHROPIC_API_KEY, SEC_USER_AGENT

# 2. Create the schema
psql "$DATABASE_URL" -f db/schema.sql

# 3. Install backend deps
cd backend && pip install -r requirements.txt

# 4. Seed the watchlist (resolves CIKs from SEC's official mapping)
python ../scripts/seed_companies.py

# 5. Run the pipeline once
python -m app.jobs.collect_filings
python -m app.jobs.generate_daily_report

# 6. (optional) Serve the read API
uvicorn app.main:app --reload
```

## Scheduling

The default cadence is once daily after U.S. market close. The GitHub Actions
workflow (`.github/workflows/daily.yml`) runs both jobs and is also manually
triggerable (`workflow_dispatch`). Add `DATABASE_URL`, `ANTHROPIC_API_KEY`,
`SEC_USER_AGENT`, and optionally `RESEND_API_KEY` / `REPORT_RECIPIENT_EMAIL` as
repo secrets. Note: GitHub cron is UTC and does not adjust for U.S. daylight
saving — see the comment in the workflow.

## Status

MVP scaffold. Phases 1–4 (collection → parsing → extraction → daily report) are
wired end-to-end; the Next.js dashboard (Phase 5) is not built yet. See
`CLAUDE.md → MVP Development Plan` and `Future Extensions`.

## Disclaimer

This project is for informational and research purposes only and does not
constitute financial advice.
