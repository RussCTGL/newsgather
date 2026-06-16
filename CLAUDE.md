# CLAUDE.md

## Project Name

**Signal10Q — SEC Filing & Earnings Intelligence Agent**

## Project Goal

Build an autonomous financial intelligence agent that monitors SEC filings and earnings-related materials, extracts material business and financial signals, compares them against prior company disclosures, and generates concise analyst-style reports.

This is **not** an investment recommendation engine.
The product should be positioned as a **financial research assistant / market intelligence system**.

The system should help users answer:

* What material filings were published today?
* What changed compared with the company’s previous disclosure?
* Are there new risks, guidance changes, accounting changes, litigation updates, or business model shifts?
* Which companies or sectors may be affected?
* What should an analyst pay attention to next?

---

## Core Product Scope

### MVP Focus

The MVP should focus on public company SEC filings.

Primary filing types:

* `10-K`
* `10-Q`
* `8-K`
* `S-1`
* `DEF 14A`
* `13F`
* `Form 4`

Initial watchlist:

```txt
NVDA
AMD
AVGO
ARM
TSM
ASML
MSFT
GOOGL
META
AMZN
TSLA
AAPL
PLTR
SMCI
```

Primary sectors:

```txt
AI
Semiconductors
Cloud
Big Tech
Data Center Infrastructure
High-growth software
```

---

## Product Positioning

The project should feel like a lightweight version of:

* Bloomberg filing alert
* AlphaSense document intelligence
* Tegus transcript intelligence
* FinChat-style company research
* Analyst workflow automation

But the MVP must remain simple, low-cost, and portfolio-friendly.

One-line pitch:

> An autonomous SEC filing intelligence agent that detects material changes in public company disclosures and generates structured analyst-style briefs with citations.

---

## Important Compliance Rules

Do **not** generate direct investment advice.

Avoid language like:

* “Buy this stock”
* “Sell this stock”
* “This stock will go up”
* “Guaranteed upside”
* “You should invest in…”

Use language like:

* “Potentially bullish signal”
* “Potentially bearish signal”
* “May increase uncertainty”
* “Could affect investor sentiment”
* “Worth monitoring”
* “Not financial advice”

Every report should include:

```txt
This report is for informational and research purposes only and does not constitute financial advice.
```

---

## Target Users

Primary users:

* Retail investors who follow AI / semiconductor stocks
* Finance students
* CS students interested in fintech
* Junior analysts
* Small research teams
* People preparing for finance / fintech interviews

---

## Tech Stack

Preferred stack:

```txt
Frontend: Next.js + Tailwind
Backend: Python FastAPI
Database: Supabase Postgres
Vector DB: pgvector
LLM: Claude / OpenAI
Scheduler: GitHub Actions, cron-job.org, APScheduler, or Render Cron
Email: Resend / SendGrid / Gmail SMTP
Data source: SEC EDGAR
```

For MVP, prioritize Python backend and report generation before frontend polish.

---

## High-Level Architecture

```txt
Scheduler
   ↓
SEC filing collector
   ↓
Raw filing storage
   ↓
Filing parser
   ↓
Section extractor
   ↓
LLM structured extraction
   ↓
Change detection
   ↓
Signal scoring
   ↓
Daily report generator
   ↓
Email / dashboard / markdown archive
```

---

## Automation & Daily Run Design

This system is designed to run **unattended on a daily schedule**. No human is watching when it executes, so the pipeline must be **idempotent, incremental, observable, and fail-safe**.

### Run Cadence

* Default: run **once per day after U.S. market close**, around **22:30 ET** (EDGAR accepts filings until ~22:00 ET, so a late-evening run captures the full day).
* Use **UTC in code and cron**; convert for display only. Be explicit about ET ↔ UTC and U.S. daylight saving.
* Optionally run a second intraday pass (e.g., midday ET) to surface material `8-K` filings sooner. MVP can stay a single daily run.
* Skip non-trading days where practical, but a no-op run on weekends/holidays must exit cleanly (see *Empty-Day Handling*).

### Recommended Scheduler

* **Primary (MVP): GitHub Actions cron** — free, version-controlled, portfolio-friendly, no server to maintain. Store secrets in repo/Actions secrets.
* Alternatives: Render Cron, cron-job.org hitting a FastAPI endpoint, or APScheduler inside a long-running process.

```yaml
# .github/workflows/daily.yml
name: daily-intelligence
on:
  schedule:
    - cron: "30 2 * * *"   # 02:30 UTC ≈ 22:30 ET (EST). Re-check offset during U.S. DST.
  workflow_dispatch: {}      # allow manual trigger
jobs:
  run:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -r backend/requirements.txt
      - run: python backend/app/jobs/collect_filings.py
      - run: python backend/app/jobs/generate_daily_report.py
    # provide SEC_USER_AGENT, DATABASE_URL, ANTHROPIC_API_KEY, RESEND_API_KEY via secrets
```

### Idempotency & Deduplication

Re-running the same day (manual retry, overlapping schedules, restarts) must **never** create duplicates or double-spend LLM tokens.

* **`accession_number` is the dedup key** for filings (already `unique` in the schema). Always `INSERT ... ON CONFLICT (accession_number) DO NOTHING`.
* Track per-filing processing state with a `status` column (`new → parsed → extracted → scored → reported`). Each stage only acts on filings not yet past that stage.
* Never re-run LLM extraction on a filing already marked `extracted` unless explicitly forced (e.g., a `--reprocess` flag).
* The daily report for a given `report_date` is **upserted** (`daily_reports.report_date` is `unique`), so a re-run regenerates rather than duplicates.

### Incremental Fetching (Watermark)

* Track the last-seen filing per company so each run only pulls **new** filings, not the full history.
* Use SEC EDGAR's per-company submissions feed and filter out any `accession_number` already in the DB, and/or store a `last_filing_date` watermark per company.
* On the very first run, optionally backfill the most recent N filings per company (`scripts/backfill_filings.py`), then switch to incremental.

### Error Handling & Alerting

Because the run is unattended:

* **Isolate failures per company/filing.** One company's fetch or one filing's LLM extraction failing must not abort the whole run — log it, mark the filing `failed`, continue.
* **Retry transient errors** (HTTP 429/5xx, network, LLM timeouts) with exponential backoff and a capped retry count.
* **Surface failures actively.** On any failed stage, send an alert (email/Slack/Discord) and exit the job with a **non-zero status** so the scheduler marks the run red. A silent failure is the worst outcome.
* **Still produce a report** if there is any new material, even when some filings failed — note degraded coverage in the report.

### Observability (Run Logging)

* Persist every run to a `job_runs` table (see schema): start/end time, job name, counts (filings fetched / parsed / extracted / failed), status, and an error summary.
* Log structured lines per stage so a failed unattended run can be diagnosed from logs alone.

### Empty-Day Handling

* Many days will have **no new material filings** for the watchlist (weekends, holidays, quiet days).
* This is a **success, not an error**: record the run, skip report generation, and exit 0.
* Do not email an empty report by default.

### Cost & Rate Control

* Respect SEC fair access: **max 10 requests/sec**, descriptive `User-Agent`, cache responses.
* Cap LLM spend per run: chunk large filings, set a max-filings-per-run guard, and prefer a cheaper model for first-pass triage if volume spikes.

---

## Core Modules

### 1. SEC Collector

Responsibilities:

* Fetch recent filings from SEC EDGAR.
* Support watchlist by ticker / CIK.
* Store filing metadata:

  * ticker
  * CIK
  * company name
  * form type
  * filing date
  * accession number
  * filing URL
  * primary document URL
  * filing title
  * raw text path
  * created timestamp

Must respect SEC fair access behavior:

* Use a clear `User-Agent`.
* Add reasonable rate limiting.
* Cache responses where possible.
* Avoid aggressive scraping.

Example User-Agent format:

```txt
Signal10Q/0.1 contact: your-email@example.com
```

---

### 2. Filing Parser

Responsibilities:

* Convert SEC filing HTML into clean text.
* Remove excessive whitespace.
* Preserve section headings.
* Extract useful sections.

Important sections by filing type:

#### 10-K / 10-Q

```txt
Item 1. Business
Item 1A. Risk Factors
Item 2. Management's Discussion and Analysis
Item 3. Quantitative and Qualitative Disclosures About Market Risk
Item 7. Management's Discussion and Analysis
Item 7A. Market Risk
Financial Statements
Legal Proceedings
Controls and Procedures
```

#### 8-K

```txt
Item 1.01 Entry into a Material Definitive Agreement
Item 2.02 Results of Operations and Financial Condition
Item 2.05 Costs Associated with Exit or Disposal Activities
Item 5.02 Departure of Directors or Certain Officers
Item 7.01 Regulation FD Disclosure
Item 8.01 Other Events
Item 9.01 Financial Statements and Exhibits
```

#### S-1

```txt
Prospectus Summary
Risk Factors
Use of Proceeds
Management's Discussion and Analysis
Business
Principal Stockholders
Related Party Transactions
```

---

### 3. Structured Extraction

Use the LLM to extract structured JSON, not free-form summaries first.

The extraction result should follow this schema:

```json
{
  "company": "",
  "ticker": "",
  "form_type": "",
  "filing_date": "",
  "headline": "",
  "summary": "",
  "material_events": [
    {
      "event_type": "",
      "description": "",
      "evidence": "",
      "section": "",
      "importance": "low | medium | high",
      "sentiment": "bullish | bearish | neutral | mixed",
      "affected_metrics": [],
      "affected_segments": [],
      "time_horizon": "short_term | medium_term | long_term | unknown"
    }
  ],
  "risk_factors": [
    {
      "risk": "",
      "is_new_or_changed": true,
      "evidence": "",
      "section": "",
      "severity": "low | medium | high"
    }
  ],
  "financial_signals": [
    {
      "metric": "",
      "value": "",
      "period": "",
      "change_direction": "up | down | unchanged | unknown",
      "interpretation": "",
      "evidence": ""
    }
  ],
  "management_tone": {
    "tone": "confident | cautious | defensive | neutral | mixed",
    "reason": "",
    "evidence": ""
  },
  "watch_items": [],
  "confidence": "low | medium | high",
  "source_url": ""
}
```

---

## LLM Extraction Prompt

Use this style of prompt for filing extraction:

```txt
You are a financial document intelligence system.

Analyze the SEC filing text below and extract material business, financial, legal, and risk signals.

Rules:
- Only use facts supported by the filing text.
- Do not provide investment advice.
- Do not predict stock price movement.
- If a claim is uncertain, mark it as uncertain.
- Prefer concrete numbers, dates, named business segments, and management language.
- Return strict JSON only.
- Do not include markdown.

Focus on:
- Revenue or margin changes
- Guidance changes
- Risk factor changes
- Litigation or regulatory issues
- Debt, liquidity, or going-concern concerns
- Customer concentration
- Supply chain constraints
- AI, cloud, semiconductor, or data center exposure
- Capex changes
- Executive departures
- Acquisitions or divestitures
- Material contracts
- Accounting policy changes
```

---

## Change Detection

The agent should compare current filing sections against prior filings from the same company.

For MVP, implement simple comparison:

```txt
current 10-Q Risk Factors vs previous 10-Q Risk Factors
current 10-K Risk Factors vs previous 10-K Risk Factors
current MD&A vs previous MD&A
```

Detect:

* Added paragraphs
* Removed paragraphs
* Significant wording changes
* New risk keywords
* New business segments
* New customer/supplier mentions
* New legal or regulatory language

Use embeddings or text similarity later.
For first version, simple section-level diff is acceptable.

---

## Signal Scoring

Each extracted event should receive a score.

Suggested scoring:

```txt
materiality_score =
    filing_type_weight
  + section_weight
  + keyword_weight
  + numeric_change_weight
  + novelty_weight
  + LLM_importance_score
```

Example weights:

```txt
8-K material event: high
10-Q risk factor change: medium-high
10-K business description change: medium
Form 4 insider transaction: medium
13F position change: medium
DEF 14A governance change: low-medium
```

High-priority signals:

```txt
bankruptcy
going concern
SEC investigation
DOJ investigation
restatement
material weakness
CEO resignation
CFO resignation
guidance withdrawn
major customer loss
export restriction
supply constraint
margin compression
large impairment
debt covenant breach
liquidity concern
```

---

## Report Format

Generate two report types:

### 1. Filing Brief

One report per important filing.

```md
# Filing Brief: [Company] ([Ticker])

**Filing Type:**  
**Filing Date:**  
**Source:**  
**Signal Rating:** High / Medium / Low  
**Overall Tone:** Bullish / Bearish / Neutral / Mixed  

## Executive Summary

2–4 sentences explaining what changed and why it matters.

## Key Signals

### 1. [Signal Title]

**Type:** Risk / Financial / Legal / Management / Strategy  
**Importance:** High / Medium / Low  
**Interpretation:**  
**Evidence:** Short quote or paraphrase from filing section.

## What Changed

Compare this filing with the prior relevant filing.

## Watch Items

- Item 1
- Item 2
- Item 3

## Research Disclaimer

This report is for informational and research purposes only and does not constitute financial advice.
```

### 2. Daily Market Intelligence Report

One report per day.

```md
# Daily SEC & Earnings Intelligence Brief

**Date:** YYYY-MM-DD  
**Coverage:** AI, Semiconductors, Cloud, Big Tech  

## Executive Summary

Summarize the most important filing signals of the day.

## Top Filing Signals

### 1. [Company] ([Ticker]) — [Signal Headline]

**Filing:** 10-Q / 8-K / 10-K  
**Signal Type:** Risk / Financial / Legal / Strategy / Management  
**Importance:** High / Medium / Low  
**Potential Market Relevance:**  
**Source:** SEC filing URL

## Company Watchlist

| Ticker | Filing | Signal | Importance | Tone |
|---|---|---|---|---|

## Themes Detected Today

- AI capex
- Data center demand
- Margin pressure
- Export control risk
- Supply chain constraints
- Regulatory risk

## Watch Tomorrow

- Companies with expected filings
- Earnings dates
- Macro events if relevant

## Disclaimer

This report is for informational and research purposes only and does not constitute financial advice.
```

---

## Database Schema

Use this as the initial schema.

```sql
create table companies (
  id uuid primary key default gen_random_uuid(),
  ticker text unique not null,
  cik text unique not null,
  name text not null,
  sector text,
  industry text,
  created_at timestamptz default now()
);

create table filings (
  id uuid primary key default gen_random_uuid(),
  company_id uuid references companies(id),
  ticker text not null,
  cik text not null,
  form_type text not null,
  filing_date date not null,
  accession_number text unique not null,
  filing_url text not null,
  primary_document_url text,
  raw_text text,
  status text not null default 'new',  -- new | parsed | extracted | scored | reported | failed
  error text,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

create table filing_sections (
  id uuid primary key default gen_random_uuid(),
  filing_id uuid references filings(id),
  section_name text not null,
  section_text text not null,
  embedding vector(1536),
  created_at timestamptz default now()
);

create table extracted_signals (
  id uuid primary key default gen_random_uuid(),
  filing_id uuid references filings(id),
  ticker text not null,
  signal_type text not null,
  headline text not null,
  description text not null,
  evidence text,
  section_name text,
  importance text,
  sentiment text,
  confidence text,
  score numeric,
  json_payload jsonb,
  created_at timestamptz default now()
);

create table daily_reports (
  id uuid primary key default gen_random_uuid(),
  report_date date unique not null,
  markdown text not null,
  json_payload jsonb,
  created_at timestamptz default now()
);

-- Tracks every scheduled/unattended run for idempotency, observability, and alerting.
create table job_runs (
  id uuid primary key default gen_random_uuid(),
  job_name text not null,                -- e.g. collect_filings | generate_daily_report
  run_date date not null,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  status text not null default 'running', -- running | success | partial | failed | no_op
  filings_fetched int default 0,
  filings_parsed int default 0,
  filings_extracted int default 0,
  filings_failed int default 0,
  error_summary text,
  created_at timestamptz default now()
);
```

---

## Suggested Folder Structure

```txt
signal10q/
  README.md
  CLAUDE.md
  .env.example
  backend/
    app/
      main.py
      config.py
      db.py
      models/
      services/
        sec_client.py
        filing_parser.py
        section_extractor.py
        llm_extractor.py
        change_detector.py
        signal_scorer.py
        report_generator.py
        email_sender.py
      jobs/
        collect_filings.py
        generate_daily_report.py
      prompts/
        filing_extraction.txt
        daily_report.txt
    requirements.txt
  frontend/
    app/
    components/
    lib/
    package.json
  scripts/
    seed_companies.py
    backfill_filings.py
  reports/
    daily/
    filings/
```

---

## Environment Variables

Use `.env.example`:

```txt
SUPABASE_URL=
SUPABASE_SERVICE_ROLE_KEY=
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
SEC_USER_AGENT=
RESEND_API_KEY=
REPORT_RECIPIENT_EMAIL=
DATABASE_URL=
```

Never commit real API keys.

---

## MVP Development Plan

### Phase 1 — Filing Collection

Build:

* company watchlist
* CIK mapping
* SEC recent filings fetcher
* database insert logic
* raw filing download
* rate limiting

Success criteria:

```txt
Can fetch latest 10-K, 10-Q, and 8-K filings for watchlist companies.
```

---

### Phase 2 — Parsing

Build:

* HTML to text conversion
* section extraction
* filing metadata normalization
* local cache

Success criteria:

```txt
Can extract Risk Factors, MD&A, and 8-K item sections.
```

---

### Phase 3 — LLM Extraction

Build:

* chunking
* structured JSON extraction
* validation
* retry on invalid JSON
* save extracted signals

Success criteria:

```txt
Can turn one filing into structured material signals.
```

---

### Phase 4 — Daily Report

Build:

* score signals
* select top signals
* generate markdown report
* save to database
* optionally email report

Success criteria:

```txt
Every day, the system can generate a concise markdown report from new filings.
```

---

### Phase 5 — Dashboard

Build:

* daily report page
* company page
* filing detail page
* signal table
* search/filter by ticker, filing type, importance, and sentiment

Success criteria:

```txt
User can browse reports and inspect filing-derived signals.
```

---

## Coding Guidelines

General rules:

* Prefer clean, modular Python.
* Keep services small and testable.
* Use type hints.
* Use Pydantic models for structured data.
* Validate all LLM JSON outputs.
* Log every scheduled job.
* Fail gracefully when SEC or LLM API fails.
* Cache filings to avoid repeated downloads.
* Never hallucinate missing data.
* Every generated claim should trace back to a filing section or source URL.

---

## LLM Output Validation

For every LLM response:

1. Parse JSON.
2. Validate against Pydantic schema.
3. If invalid, retry once with a repair prompt.
4. If still invalid, save raw response for debugging and mark extraction as failed.

Do not silently accept malformed outputs.

---

## Testing Priorities

Prioritize tests for:

* SEC URL construction
* CIK normalization
* filing metadata parsing
* HTML-to-text cleaning
* section extraction
* JSON validation
* signal scoring
* report generation

Mock LLM calls in unit tests.

---

## Example Commands

```bash
# install backend dependencies
cd backend
pip install -r requirements.txt

# seed company watchlist
python ../scripts/seed_companies.py

# collect recent filings
python app/jobs/collect_filings.py

# generate daily report
python app/jobs/generate_daily_report.py

# run backend
uvicorn app.main:app --reload
```

---

## README Requirements

The README should explain:

* What the project does
* Why it matters
* Architecture diagram
* Tech stack
* Data pipeline
* Example report
* Screenshots
* How to run locally
* Future improvements
* Disclaimer

Good README headline:

```txt
Signal10Q: Autonomous SEC Filing Intelligence Agent
```

---

## Resume Bullet Target

The final project should support this resume bullet:

```txt
Built an autonomous financial intelligence agent that monitors SEC filings, extracts material risk and business signals using LLM-based structured extraction, compares disclosures against prior filings, and generates citation-backed analyst-style daily reports.
```

---

## Future Extensions

After MVP:

* Add earnings call transcript analysis
* Add stock price reaction after filing
* Add event timeline per company
* Add alert system for high-priority signals
* Add 13F institutional ownership tracker
* Add insider transaction tracker
* Add sector-level theme detection
* Add RAG chat over company filings
* Add backtesting of filing signals vs price movement
* Add Slack / Discord / email delivery
* Add watchlist customization
* Add PDF export
* Add multilingual summaries

---

## What Not To Build First

Avoid these in MVP:

* Real-time trading signals
* Options data
* Complex portfolio recommendations
* Broker integration
* Paid subscription logic
* Social features
* Overdesigned dashboard
* Mobile app
* High-frequency market data

Focus on:

```txt
filing collection → extraction → signal scoring → daily report
```

---

## Definition of Done for MVP

The MVP is done when:

```txt
1. A user can define a ticker watchlist.
2. The system fetches new SEC filings daily.
3. The system parses relevant filing sections.
4. The system extracts structured financial signals.
5. The system scores signal importance.
6. The system generates a daily markdown report.
7. The report includes source links and disclaimers.
8. The system runs automatically on a daily schedule with no human in the loop.
9. Re-running a day is idempotent: no duplicate filings, no duplicate LLM spend, report is regenerated not duplicated.
10. Each run only processes new filings (incremental, watermark-based).
11. Failures are isolated per filing, retried on transient errors, logged to `job_runs`, and surfaced via an alert + non-zero exit code.
12. Days with no new material filings complete cleanly as a no-op (no error, no empty email).
```

---

## Project Philosophy

The project should optimize for:

```txt
Trust > speed
Evidence > speculation
Structured extraction > vague summary
Research assistance > investment advice
Low cost > overengineering
Clear architecture > flashy UI
```

The strongest version of this project is not a chatbot.

It is a reliable financial document intelligence pipeline.
