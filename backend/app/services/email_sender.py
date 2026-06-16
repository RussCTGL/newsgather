"""Email delivery for daily reports and failure alerts.

Provider selection (first configured wins):
  1. Gmail SMTP  — set GMAIL_ADDRESS + GMAIL_APP_PASSWORD (+ REPORT_RECIPIENT_EMAIL)
  2. Resend      — set RESEND_API_KEY (+ REPORT_RECIPIENT_EMAIL)
Otherwise send is skipped cleanly so the pipeline runs without email configured.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

import httpx

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

_RESEND_URL = "https://api.resend.com/emails"


def send_email(subject: str, body_text: str, html_body: str | None = None) -> bool:
    """Send an email via the configured provider. Returns True if sent.

    `body_text` is the plain-text body/fallback; `html_body` (optional) is the
    rich HTML rendered by email clients that support it.
    """
    settings = get_settings()
    if not settings.report_recipient_email:
        logger.info("REPORT_RECIPIENT_EMAIL not set; skipping send: %s", subject)
        return False

    if settings.gmail_address and settings.gmail_app_password:
        return _send_via_gmail(settings, subject, body_text, html_body)
    if settings.resend_api_key:
        return _send_via_resend(settings, subject, body_text, html_body)

    logger.info("No email provider configured; skipping send: %s", subject)
    return False


def _send_via_gmail(settings: Settings, subject: str, text: str, html_body: str | None) -> bool:
    msg = EmailMessage()
    msg["From"] = settings.gmail_address
    msg["To"] = settings.report_recipient_email
    msg["Subject"] = subject
    msg.set_content(text)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as smtp:
        smtp.login(settings.gmail_address, settings.gmail_app_password)
        smtp.send_message(msg)
    logger.info("Sent email via Gmail: %s", subject)
    return True


def _send_via_resend(settings: Settings, subject: str, text: str, html_body: str | None) -> bool:
    payload = {
        "from": "Signal10Q <onboarding@resend.dev>",
        "to": [settings.report_recipient_email],
        "subject": subject,
        "text": text,
    }
    if html_body:
        payload["html"] = html_body
    resp = httpx.post(
        _RESEND_URL,
        headers={"Authorization": f"Bearer {settings.resend_api_key}"},
        json=payload,
        timeout=30.0,
    )
    resp.raise_for_status()
    logger.info("Sent email via Resend: %s", subject)
    return True


def send_alert(message: str) -> None:
    """Best-effort failure alert for unattended runs; never raises."""
    try:
        send_email("[Signal10Q] Run alert", message)
    except Exception:  # noqa: BLE001 — alerting must not mask the original error
        logger.exception("Failed to send alert email")
