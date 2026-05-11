"""SMTP and dry-run email delivery for generated finance emails."""

from __future__ import annotations

import html
import logging
import smtplib
import sys
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from agent.config import (
    DRY_RUN_LOG_PATH,
    SEND_STATUS_DRY_RUN,
    SEND_STATUS_FAILED,
    SEND_STATUS_SENT,
    SMTP_TIMEOUT_SECONDS,
    Settings,
)
from schemas.models import GeneratedEmail

logger = logging.getLogger(__name__)


def mask_email(email: str) -> str:
    """Mask an email address for logs.

    Args:
        email: Raw email address.

    Returns:
        Masked email address such as r***@domain.com.
    """
    local, _, domain = email.partition("@")
    if not domain:
        return "***"
    first = local[:1] or "*"
    return f"{first}***@{domain}"


class EmailSender:
    """Send generated emails through SMTP or record dry-run previews."""

    def __init__(self, settings: Settings):
        """Initialise sender behavior from settings.

        Args:
            settings: Loaded application settings.

        Raises:
            ValueError: If live SMTP sender domain does not match SENDER_DOMAIN.
        """
        self.settings = settings
        self.dry_run = settings.DRY_RUN
        self._validate_sender_domain()

    def send(self, email: GeneratedEmail) -> GeneratedEmail:
        """Send email or log a dry-run preview.

        Args:
            email: Generated email payload.

        Returns:
            Updated GeneratedEmail with send_status and optional error_message.
        """
        if self.dry_run:
            self._dry_run_log(email)
            return email.model_copy(update={"send_status": SEND_STATUS_DRY_RUN, "error_message": None})

        try:
            self._send_smtp(email)
            logger.info("Sent email to %s for %s", mask_email(email.client_email), email.invoice_no)
            return email.model_copy(update={"send_status": SEND_STATUS_SENT, "error_message": None})
        except (OSError, smtplib.SMTPException, ValueError) as exc:
            logger.error("Failed sending email to %s for %s: %s", mask_email(email.client_email), email.invoice_no, exc)
            return email.model_copy(update={"send_status": SEND_STATUS_FAILED, "error_message": str(exc)})

    def _send_smtp(self, email: GeneratedEmail) -> None:
        """Send an email over SMTP with TLS.

        Args:
            email: Generated email payload.

        Raises:
            smtplib.SMTPException: If SMTP delivery fails.
            OSError: If the network connection fails.
        """
        message = MIMEMultipart("alternative")
        message["Subject"] = email.subject
        message["From"] = f"{self.settings.SENDER_NAME} <{self.settings.SMTP_USER}>"
        message["To"] = email.client_email

        plain_text = email.body
        html_body = f"<html><body><pre>{html.escape(email.body)}</pre></body></html>"
        message.attach(MIMEText(plain_text, "plain", "utf-8"))
        message.attach(MIMEText(html_body, "html", "utf-8"))

        with smtplib.SMTP(self.settings.SMTP_HOST, self.settings.SMTP_PORT, timeout=SMTP_TIMEOUT_SECONDS) as smtp:
            smtp.starttls()
            smtp.login(self.settings.SMTP_USER, self.settings.SMTP_PASSWORD)
            smtp.sendmail(self.settings.SMTP_USER, [email.client_email], message.as_string())

    def _dry_run_log(self, email: GeneratedEmail) -> None:
        """Print and append a dry-run email preview.

        Args:
            email: Generated email payload.
        """
        block = (
            f"\n[DRY RUN] Would send to: {email.client_email}\n"
            f"Subject: {email.subject}\n\n"
            f"{email.body}\n"
            f"{'-' * 72}\n"
        )
        path = Path(DRY_RUN_LOG_PATH)
        with path.open("a", encoding="utf-8") as handle:
            timestamp = datetime.now(timezone.utc).isoformat()
            handle.write(f"{timestamp}\n{block}")
        self._print_utf8(block)

    def _validate_sender_domain(self) -> None:
        """Ensure SMTP_USER domain matches SENDER_DOMAIN.

        Raises:
            ValueError: If SMTP_USER domain and SENDER_DOMAIN do not match.
        """
        if "@" not in self.settings.SMTP_USER:
            return
        smtp_domain = self.settings.SMTP_USER.rsplit("@", 1)[1].lower()
        expected_domain = self.settings.SENDER_DOMAIN.lower()
        if smtp_domain != expected_domain:
            raise ValueError("SMTP_USER domain must match SENDER_DOMAIN")

    def _print_utf8(self, text: str) -> None:
        """Print UTF-8 text safely on Windows consoles.

        Args:
            text: Text block to print.
        """
        try:
            sys.stdout.buffer.write(text.encode("utf-8"))
            sys.stdout.buffer.flush()
        except (AttributeError, OSError, UnicodeError):
            encoding = sys.stdout.encoding or "utf-8"
            print(text.encode(encoding, errors="replace").decode(encoding))
