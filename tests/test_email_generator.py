"""Tests for the OpenAI email generator wrapper."""

from __future__ import annotations

from datetime import date
from unittest.mock import Mock, patch

import pytest

from agent.config import Settings
from agent.email_generator import EmailGenerationError, EmailGenerator
from schemas.models import InvoiceRecord


def make_invoice() -> InvoiceRecord:
    """Create a valid invoice fixture.

    Args:
        None.

    Returns:
        InvoiceRecord test fixture.
    """
    return InvoiceRecord(
        invoice_no="INV-2025-201",
        client_name="Acme India",
        client_email="ap@acme.in",
        amount_inr=75000,
        due_date=date(2026, 5, 1),
        days_overdue=10,
        follow_up_count=1,
        contact_person="Priya Rao",
        payment_link_suffix="INV-2025-201",
        stage=2,
    )


def make_response(content: str) -> Mock:
    """Create a mock OpenAI response.

    Args:
        content: Message content returned by the mocked model.

    Returns:
        Mock response object.
    """
    response = Mock()
    response.choices = [Mock(message=Mock(content=content))]
    response.usage = {"total_tokens": 42}
    return response


def make_settings() -> Settings:
    """Create test settings with a fake API key.

    Args:
        None.

    Returns:
        Settings instance for tests.
    """
    return Settings(OPENAI_API_KEY="sk-test")


@patch("agent.email_generator.openai.OpenAI")
def test_valid_llm_response_returns_generated_email(mock_openai: Mock) -> None:
    """Return GeneratedEmail for valid JSON model output.

    Args:
        mock_openai: Patched OpenAI client constructor.

    Returns:
        None.
    """
    client = Mock()
    client.chat.completions.create.return_value = make_response(
        '{"subject":"Payment follow-up","body":"Invoice #INV-2025-201 for ₹75,000 is pending."}'
    )
    mock_openai.return_value = client

    email = EmailGenerator(make_settings()).generate(make_invoice())

    assert email.invoice_no == "INV-2025-201"
    assert email.subject == "Payment follow-up"
    assert email.stage == 2


@patch("agent.email_generator.openai.OpenAI")
def test_invalid_json_triggers_retry(mock_openai: Mock) -> None:
    """Retry once after invalid JSON and return the second valid response.

    Args:
        mock_openai: Patched OpenAI client constructor.

    Returns:
        None.
    """
    client = Mock()
    client.chat.completions.create.side_effect = [
        make_response("not-json"),
        make_response('{"subject":"Retry ok","body":"Invoice #INV-2025-201 for ₹75,000 is pending."}'),
    ]
    mock_openai.return_value = client

    email = EmailGenerator(make_settings()).generate(make_invoice())

    assert email.subject == "Retry ok"
    assert client.chat.completions.create.call_count == 2


@patch("agent.email_generator.openai.OpenAI")
def test_two_failed_json_parses_raise_generation_error(mock_openai: Mock) -> None:
    """Raise EmailGenerationError after two invalid JSON responses.

    Args:
        mock_openai: Patched OpenAI client constructor.

    Returns:
        None.
    """
    client = Mock()
    client.chat.completions.create.side_effect = [make_response("bad"), make_response("still bad")]
    mock_openai.return_value = client

    with pytest.raises(EmailGenerationError):
        EmailGenerator(make_settings()).generate(make_invoice())


@patch("agent.email_generator.openai.OpenAI")
def test_required_fields_present_in_output(mock_openai: Mock) -> None:
    """Generated output includes all required metadata fields.

    Args:
        mock_openai: Patched OpenAI client constructor.

    Returns:
        None.
    """
    client = Mock()
    client.chat.completions.create.return_value = make_response(
        '{"subject":"Payment follow-up","body":"Invoice #INV-2025-201 for ₹75,000 is pending."}'
    )
    mock_openai.return_value = client

    email = EmailGenerator(make_settings()).generate(make_invoice())

    assert email.invoice_no
    assert email.subject
    assert email.body
    assert email.stage
    assert email.timestamp
