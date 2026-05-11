"""LLM-backed personalised email generation."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ValidationError

try:
    import openai
except ModuleNotFoundError:
    class _MissingOpenAI:
        """Fallback namespace so tests can patch agent.email_generator.openai.OpenAI."""

        class OpenAI:
            """Placeholder OpenAI client that fails only when used."""

            def __init__(self, *_args: Any, **_kwargs: Any) -> None:
                """Create a placeholder client.

                Args:
                    *_args: Ignored positional arguments.
                    **_kwargs: Ignored keyword arguments.
                """

            def __getattr__(self, name: str) -> Any:
                """Raise an informative error when the SDK is unavailable.

                Args:
                    name: Requested attribute name.

                Raises:
                    RuntimeError: Always, because the SDK is not installed.
                """
                raise RuntimeError("openai package is not installed") from None

    openai = _MissingOpenAI()

from agent.config import (
    DEFAULT_MODEL,
    LLM_RATE_LIMIT_SLEEP_SECONDS,
    MAX_LLM_TOKENS,
    SEND_STATUS_DRY_RUN,
    Settings,
)
from agent.tone_engine import get_stage_instructions, get_tone_label
from prompts.email_prompts import SYSTEM_PROMPT, format_inr, user_prompt_template
from schemas.models import GeneratedEmail, InvoiceRecord

logger = logging.getLogger(__name__)


class EmailGenerationError(Exception):
    """Raised when the LLM cannot produce a valid email payload."""


class HallucinationError(EmailGenerationError):
    """Raised when generated output omits or changes source invoice facts."""


class _EmailPayload(BaseModel):
    """Strict schema for LLM email content."""

    subject: str
    body: str


class EmailGenerator:
    """Generate personalised invoice follow-up emails with GPT-4o Mini."""

    def __init__(self, settings: Settings):
        """Initialise the OpenAI client.

        Args:
            settings: Loaded application settings.
        """
        self.settings = settings
        self.client = openai.OpenAI(api_key=settings.OPENAI_API_KEY) if settings.OPENAI_API_KEY else None

    def generate(self, invoice: InvoiceRecord) -> GeneratedEmail:
        """Call GPT-4o Mini to generate a personalised email.

        Args:
            invoice: Validated invoice record.

        Returns:
            GeneratedEmail containing validated subject, body, metadata, and timestamp.

        Raises:
            EmailGenerationError: If two generation attempts fail validation.
        """
        stage_instructions = get_stage_instructions(invoice.stage)
        prompt = user_prompt_template(invoice, stage_instructions)

        if self.client is None:
            logger.warning("OPENAI_API_KEY is empty; using deterministic local email fallback")
            payload = self._fallback_payload(invoice)
            self._validate_against_invoice(payload, invoice)
            return self._to_generated_email(invoice, payload)

        last_error: Exception | None = None
        for attempt in range(2):
            try:
                payload = self._call_llm(prompt, attempt)
                self._validate_against_invoice(payload, invoice)
                time.sleep(LLM_RATE_LIMIT_SLEEP_SECONDS)
                return self._to_generated_email(invoice, payload)
            except (json.JSONDecodeError, ValidationError, KeyError, HallucinationError, RuntimeError) as exc:
                last_error = exc
                logger.warning("Email generation attempt %s failed for %s: %s", attempt + 1, invoice.invoice_no, exc)

        raise EmailGenerationError(f"Failed to generate valid email for {invoice.invoice_no}") from last_error

    def _call_llm(self, prompt: str, attempt: int) -> _EmailPayload:
        """Call the OpenAI chat completions API and parse JSON output.

        Args:
            prompt: User prompt containing invoice facts.
            attempt: Zero-based retry attempt number.

        Returns:
            Validated email payload.

        Raises:
            json.JSONDecodeError: If the response is not JSON.
            ValidationError: If required keys are missing or wrong.
            RuntimeError: If the client is unavailable.
        """
        if self.client is None:
            raise RuntimeError("OpenAI client is not configured")
        retry_suffix = ""
        if attempt:
            retry_suffix = "\nPrevious output was invalid. Return ONLY strict JSON with subject and body."
        response = self.client.chat.completions.create(
            model=DEFAULT_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"{prompt}{retry_suffix}"},
            ],
            max_tokens=MAX_LLM_TOKENS,
            response_format={"type": "json_object"},
        )
        if getattr(response, "usage", None):
            logger.debug("OpenAI token usage: %s", response.usage)
        content = response.choices[0].message.content
        parsed = json.loads(content)
        return _EmailPayload.model_validate(parsed)

    def _validate_against_invoice(self, payload: _EmailPayload, invoice: InvoiceRecord) -> None:
        """Validate generated content contains immutable invoice facts.

        Args:
            payload: Parsed LLM output.
            invoice: Source invoice record.

        Raises:
            HallucinationError: If the output omits invoice number or source amount.
        """
        body = payload.body
        formatted_amount = format_inr(invoice.amount_inr)
        raw_amount = str(invoice.amount_inr)
        integer_amount = str(int(invoice.amount_inr))
        if invoice.invoice_no not in body:
            raise HallucinationError("Generated body does not contain the invoice number")
        if formatted_amount not in body and raw_amount not in body and integer_amount not in body:
            raise HallucinationError("Generated body does not contain the invoice amount")

    def _to_generated_email(self, invoice: InvoiceRecord, payload: _EmailPayload) -> GeneratedEmail:
        """Convert parsed payload to the public GeneratedEmail model.

        Args:
            invoice: Source invoice record.
            payload: Validated subject/body payload.

        Returns:
            GeneratedEmail model with metadata populated.
        """
        return GeneratedEmail(
            invoice_no=invoice.invoice_no,
            client_email=invoice.client_email,
            subject=payload.subject,
            body=payload.body,
            stage=invoice.stage,
            tone_label=get_tone_label(invoice.stage),
            timestamp=datetime.now(timezone.utc),
            send_status=SEND_STATUS_DRY_RUN,
        )

    def _fallback_payload(self, invoice: InvoiceRecord) -> _EmailPayload:
        """Create a deterministic development email when no API key is configured.

        Args:
            invoice: Source invoice record.

        Returns:
            Validated local email payload.
        """
        amount = format_inr(invoice.amount_inr)
        due_date = invoice.due_date.strftime("%d %b %Y")
        tone = get_tone_label(invoice.stage)
        subject_prefix = "Friendly Reminder" if invoice.stage == 1 else "Payment Follow-Up"
        if invoice.stage == 4:
            subject_prefix = "FINAL NOTICE"
        subject = f"{subject_prefix} - Invoice #{invoice.invoice_no} | {amount} Due"
        body = (
            f"Dear {invoice.contact_person},\n\n"
            f"This is a {tone.lower()} follow-up regarding Invoice #{invoice.invoice_no} "
            f"for {amount}, due on {due_date} and now {invoice.days_overdue} days overdue.\n\n"
            "Please use the payment link shared in your invoice record or reply with a confirmed payment date.\n\n"
            "Regards,\nFinance Team"
        )
        return _EmailPayload(subject=subject, body=body)
