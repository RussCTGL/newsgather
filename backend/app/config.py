"""Application configuration, loaded from environment / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Anchor .env to the repo root so it's found whether a process runs from the
# repo root (scripts/) or from backend/ (jobs). OS env vars still take priority,
# which is what CI relies on.
_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(_ENV_FILE), extra="ignore")

    # Database
    database_url: str = ""
    supabase_url: str = ""
    supabase_service_role_key: str = ""

    # LLM — default to the most capable model; override for cheaper triage.
    anthropic_api_key: str = ""
    llm_model: str = "claude-opus-4-8"
    openai_api_key: str = ""

    # SEC EDGAR — a descriptive User-Agent with a contact email is mandatory.
    sec_user_agent: str = "Signal10Q/0.1 contact: your-email@example.com"

    # Email delivery (optional). Gmail is used if configured, else Resend.
    gmail_address: str = ""
    gmail_app_password: str = ""  # a Google "App Password", NOT your login password
    resend_api_key: str = ""
    report_recipient_email: str = ""

    # Runtime guards
    max_filings_per_run: int = 25
    watched_form_types: str = "10-K,10-Q,8-K,S-1,DEF 14A"
    log_level: str = "INFO"

    @property
    def form_types(self) -> list[str]:
        return [f.strip() for f in self.watched_form_types.split(",") if f.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
