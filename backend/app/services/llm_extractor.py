"""LLM structured extraction via the Anthropic SDK.

Anthropic's server-side structured outputs (`messages.parse(output_format=...)`)
rejects our schema with "Schema is too complex" (three nested object lists with
many enum fields exceed its limit). Instead we follow CLAUDE.md → LLM Output
Validation: prompt for strict JSON, parse it, validate against the Pydantic
schema, and retry once with a repair prompt before giving up.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import anthropic
from pydantic import ValidationError
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.config import get_settings
from app.models import FilingExtraction

logger = logging.getLogger(__name__)

_PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "filing_extraction.txt"
_MAX_CHARS = 120_000
_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)

# Explicit JSON contract appended to the system prompt. Kept in sync with
# app/models/extraction.py by hand — these are the same fields/enums.
_JSON_CONTRACT = """
Return ONLY a single JSON object (no markdown, no code fences, no prose) with
exactly this shape:

{
  "company": str, "ticker": str, "form_type": str, "filing_date": str,
  "headline": str, "summary": str,
  "material_events": [
    {"event_type": str, "description": str, "evidence": str, "section": str,
     "importance": "low|medium|high", "sentiment": "bullish|bearish|neutral|mixed",
     "affected_metrics": [str], "affected_segments": [str],
     "time_horizon": "short_term|medium_term|long_term|unknown"}
  ],
  "risk_factors": [
    {"risk": str, "is_new_or_changed": bool, "evidence": str, "section": str,
     "severity": "low|medium|high"}
  ],
  "financial_signals": [
    {"metric": str, "value": str, "period": str,
     "change_direction": "up|down|unchanged|unknown", "interpretation": str, "evidence": str}
  ],
  "management_tone": {"tone": "confident|cautious|defensive|neutral|mixed",
                      "reason": str, "evidence": str},
  "watch_items": [str],
  "confidence": "low|medium|high",
  "source_url": str
}

Use only the allowed enum values exactly as written. Omit a list entry rather
than inventing unsupported facts. Output must be valid JSON parseable by json.loads.
"""


def _load_prompt() -> str:
    return _PROMPT_PATH.read_text(encoding="utf-8") + "\n" + _JSON_CONTRACT


def _strip_fences(text: str) -> str:
    return _FENCE_RE.sub("", text.strip())


class LLMExtractor:
    def __init__(self, client: anthropic.Anthropic | None = None) -> None:
        settings = get_settings()
        self._model = settings.llm_model
        self._client = client or anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self._system = _load_prompt()

    # Retry only transient errors — never 400s (BadRequestError) or other 4xx.
    @retry(
        retry=retry_if_exception_type(
            (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError)
        ),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        stop=stop_after_attempt(3),
        reraise=True,
    )
    def _call(self, messages: list[dict]) -> str:
        response = self._client.messages.create(
            model=self._model,
            max_tokens=8000,
            system=self._system,
            messages=messages,
        )
        if response.stop_reason == "refusal":
            raise ValueError("extraction refused by safety policy")
        return "".join(b.text for b in response.content if b.type == "text")

    def extract(
        self,
        *,
        ticker: str,
        company: str,
        form_type: str,
        filing_date: str,
        source_url: str,
        sections: dict[str, str],
    ) -> FilingExtraction:
        body = self._render_sections(sections)
        if len(body) > _MAX_CHARS:
            logger.warning("Filing %s/%s truncated for extraction (%d chars)", ticker, form_type, len(body))
            body = body[:_MAX_CHARS] + "\n\n[... truncated for length ...]"

        user_content = (
            f"Company: {company}\nTicker: {ticker}\nForm type: {form_type}\n"
            f"Filing date: {filing_date}\nSource URL: {source_url}\n\n"
            f"Filing sections:\n\n{body}"
        )
        messages: list[dict] = [{"role": "user", "content": user_content}]

        raw = self._call(messages)
        result = self._parse(raw)
        if result is None:
            # One repair attempt: show the model its bad output and ask to fix.
            messages.append({"role": "assistant", "content": raw})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "That was not valid JSON matching the required schema. "
                        "Return ONLY the corrected JSON object — no prose, no code fences."
                    ),
                }
            )
            raw = self._call(messages)
            result = self._parse(raw)

        if result is None:
            raise ValueError("extraction produced invalid JSON after repair attempt")

        result.ticker = result.ticker or ticker
        result.company = result.company or company
        result.form_type = result.form_type or form_type
        result.filing_date = result.filing_date or filing_date
        result.source_url = result.source_url or source_url
        return result

    @staticmethod
    def _parse(raw: str) -> FilingExtraction | None:
        try:
            data = json.loads(_strip_fences(raw))
            return FilingExtraction.model_validate(data)
        except (json.JSONDecodeError, ValidationError) as exc:
            logger.warning("Extraction parse/validation failed: %s", exc)
            return None

    @staticmethod
    def _render_sections(sections: dict[str, str]) -> str:
        return "\n\n".join(f"## {name}\n{text}" for name, text in sections.items())
