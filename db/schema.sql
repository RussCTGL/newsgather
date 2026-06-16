-- Signal10Q database schema (Postgres / Supabase).
-- Apply with: psql "$DATABASE_URL" -f db/schema.sql
-- pgvector is optional; only needed once embeddings are added (Phase 2+).

create extension if not exists "pgcrypto";
-- create extension if not exists vector;  -- uncomment when enabling embeddings

create table if not exists companies (
  id uuid primary key default gen_random_uuid(),
  ticker text unique not null,
  cik text unique not null,
  name text not null,
  sector text,
  industry text,
  created_at timestamptz default now()
);

create table if not exists filings (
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

create index if not exists idx_filings_status on filings(status);
create index if not exists idx_filings_ticker_date on filings(ticker, filing_date desc);

create table if not exists filing_sections (
  id uuid primary key default gen_random_uuid(),
  filing_id uuid references filings(id) on delete cascade,
  section_name text not null,
  section_text text not null,
  -- embedding vector(1536),  -- uncomment when enabling pgvector
  created_at timestamptz default now()
);

create index if not exists idx_sections_filing on filing_sections(filing_id);

create table if not exists extracted_signals (
  id uuid primary key default gen_random_uuid(),
  filing_id uuid references filings(id) on delete cascade,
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

create index if not exists idx_signals_filing on extracted_signals(filing_id);
create index if not exists idx_signals_score on extracted_signals(score desc);

create table if not exists daily_reports (
  id uuid primary key default gen_random_uuid(),
  report_date date unique not null,
  markdown text not null,
  json_payload jsonb,
  created_at timestamptz default now()
);

-- Tracks every scheduled/unattended run for idempotency, observability, and alerting.
create table if not exists job_runs (
  id uuid primary key default gen_random_uuid(),
  job_name text not null,                 -- collect_filings | generate_daily_report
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

create index if not exists idx_job_runs_name_date on job_runs(job_name, run_date desc);
