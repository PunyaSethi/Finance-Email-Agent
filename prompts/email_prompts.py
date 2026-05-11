"""Prompt templates for GPT-powered finance follow-up emails."""

from __future__ import annotations

from agent.config import PAYMENT_LINK_SEPARATOR, settings
from schemas.models import InvoiceRecord

SYSTEM_PROMPT = """
You are a professional finance communication specialist for overdue invoice recovery.
Always respond with valid JSON only, no markdown, no preamble.
The JSON schema is: {"subject": "string", "body": "string"}.
Never fabricate invoice numbers, amounts, or dates. Use only the data provided.
Never generate a generic email. Every field must be populated from input data.
Follow the supplied stage tone exactly and escalate language only within that stage.
Do not include any fields other than subject and body.
""".strip()


def format_inr(amount: float) -> str:
    """Format an INR amount with the rupee symbol and comma grouping.

    Args:
        amount: Numeric invoice amount.

    Returns:
        Formatted INR amount such as ₹75,000.
    """
    return f"₹{amount:,.0f}"


def build_payment_link(invoice: InvoiceRecord) -> str:
    """Build a payment URL from settings and invoice suffix.

    Args:
        invoice: Validated invoice record.

    Returns:
        Full payment link for the invoice.
    """
    base_url = settings.PAYMENT_PORTAL_BASE_URL.rstrip(PAYMENT_LINK_SEPARATOR)
    suffix = invoice.payment_link_suffix.strip(PAYMENT_LINK_SEPARATOR)
    return f"{base_url}{PAYMENT_LINK_SEPARATOR}{suffix}"


def user_prompt_template(invoice: InvoiceRecord, stage_instructions: dict[str, str | int]) -> str:
    """Create the user prompt for a specific invoice and escalation stage.

    Args:
        invoice: Validated invoice record.
        stage_instructions: Tone and CTA instructions from the tone engine.

    Returns:
        Prompt string containing only the data needed to write the email.
    """
    due_date = invoice.due_date.strftime("%d %b %Y")
    amount = format_inr(invoice.amount_inr)
    payment_link = build_payment_link(invoice)
    return f"""
Write one personalised finance follow-up email using these exact source facts:

client_name: {invoice.client_name}
contact_person: {invoice.contact_person}
invoice_no: {invoice.invoice_no}
amount_inr: {amount}
due_date: {due_date}
days_overdue: {invoice.days_overdue}
follow_up_count: {invoice.follow_up_count}
payment_link: {payment_link}

Stage instructions:
tone: {stage_instructions["tone"]}
key_message: {stage_instructions["key_message"]}
cta: {stage_instructions["cta"]}
urgency_level: {stage_instructions["urgency_level"]}

Return JSON only with subject and body. The body must include invoice_no and the formatted amount exactly.
""".strip()
