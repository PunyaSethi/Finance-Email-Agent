"""Main orchestration loop for the finance email agent."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from agent.audit_logger import AuditLogger
from agent.config import (
    DEFAULT_DATA_PATH,
    SEND_STATUS_ESCALATED,
    SEND_STATUS_FAILED,
    Settings,
    settings,
)
from agent.data_loader import load_invoices
from agent.email_generator import EmailGenerator
from agent.email_sender import EmailSender, mask_email
from agent.tone_engine import get_tone_label, is_escalated
from schemas.models import GeneratedEmail, InvoiceRecord

logger = logging.getLogger(__name__)


class FinanceEmailAgent:
    """Coordinate loading, generation, sending, and audit logging."""

    def __init__(self, app_settings: Settings | None = None):
        """Initialise all agent components from settings.

        Args:
            app_settings: Optional settings override for tests, CLI, or dashboard.
        """
        self.settings = app_settings or settings
        self.generator = EmailGenerator(self.settings)
        self.sender = EmailSender(self.settings)
        self.audit_logger = AuditLogger(self.settings.DB_PATH)

    def run(self, data_filepath: str = str(DEFAULT_DATA_PATH)) -> dict[str, int]:
        """Run the full agent workflow for every eligible invoice.

        Args:
            data_filepath: Path to source CSV or Excel file.

        Returns:
            Summary dictionary with total, processed, sent, dry_run, escalated, and failed.
        """
        invoices = load_invoices(data_filepath)
        summary = {"total": len(invoices), "processed": 0, "sent": 0, "dry_run": 0, "escalated": 0, "failed": 0}

        for invoice in invoices:
            label = get_tone_label(invoice.stage)
            print(f"Processing {invoice.invoice_no} (Stage {invoice.stage} - {label})...", flush=True)
            result = self._process_invoice(invoice)
            summary["processed"] += 1
            if result.send_status in summary:
                summary[result.send_status] += 1

        self._print_summary(summary)
        return summary

    def run_single(self, invoice_no: str, data_filepath: str = str(DEFAULT_DATA_PATH)) -> GeneratedEmail:
        """Run the agent for a single invoice number.

        Args:
            invoice_no: Invoice number to process.
            data_filepath: Path to source CSV or Excel file.

        Returns:
            GeneratedEmail outcome for the requested invoice.

        Raises:
            ValueError: If the invoice number is not found in the eligible source data.
        """
        invoices = load_invoices(data_filepath)
        for invoice in invoices:
            if invoice.invoice_no == invoice_no:
                result = self._process_invoice(invoice)
                print(f"Processed {invoice.invoice_no}: {result.send_status}", flush=True)
                return result
        raise ValueError(f"Invoice not found or not eligible for follow-up: {invoice_no}")

    def _process_invoice(self, invoice: InvoiceRecord) -> GeneratedEmail:
        """Process one invoice through escalation, generation, send, and audit.

        Args:
            invoice: Invoice to process.

        Returns:
            GeneratedEmail outcome, including failed or escalated states.
        """
        try:
            if is_escalated(invoice.stage):
                result = self._build_escalated_record(invoice)
            else:
                generated = self.generator.generate(invoice)
                result = self.sender.send(generated)
            self.audit_logger.log(result)
            return result
        except Exception as exc:
            logger.exception("Invoice processing failed for %s", invoice.invoice_no)
            result = self._build_failed_record(invoice, exc)
            self.audit_logger.log(result)
            return result

    def _build_escalated_record(self, invoice: InvoiceRecord) -> GeneratedEmail:
        """Build an audit-only escalation record without generating email.

        Args:
            invoice: Stage 5 invoice requiring human review.

        Returns:
            GeneratedEmail-shaped escalation record.
        """
        logger.warning("Escalated invoice %s for human review", invoice.invoice_no)
        return GeneratedEmail(
            invoice_no=invoice.invoice_no,
            client_email=invoice.client_email,
            subject=f"Legal review required - {invoice.invoice_no}",
            body=f"Invoice {invoice.invoice_no} is {invoice.days_overdue} days overdue and requires human review.",
            stage=invoice.stage,
            tone_label=get_tone_label(invoice.stage),
            timestamp=datetime.now(timezone.utc),
            send_status=SEND_STATUS_ESCALATED,
        )

    def _build_failed_record(self, invoice: InvoiceRecord, exc: Exception) -> GeneratedEmail:
        """Build an audit record for an invoice processing failure.

        Args:
            invoice: Invoice that failed processing.
            exc: Exception raised during processing.

        Returns:
            GeneratedEmail-shaped failure record.
        """
        return GeneratedEmail(
            invoice_no=invoice.invoice_no,
            client_email=invoice.client_email,
            subject=f"Generation failed - {invoice.invoice_no}",
            body="No email was sent because processing failed.",
            stage=invoice.stage,
            tone_label=get_tone_label(invoice.stage),
            timestamp=datetime.now(timezone.utc),
            send_status=SEND_STATUS_FAILED,
            error_message=str(exc),
        )

    def _print_summary(self, summary: dict[str, int]) -> None:
        """Print the final run summary table.

        Args:
            summary: Summary dictionary produced by run().
        """
        print("\nRun Summary", flush=True)
        print("=" * 32, flush=True)
        for key in ["total", "processed", "sent", "dry_run", "escalated", "failed"]:
            print(f"{key:>10}: {summary[key]}", flush=True)
        print("=" * 32, flush=True)


def describe_recipient(email: str, mask_pii: bool) -> str:
    """Return masked or raw recipient text based on settings.

    Args:
        email: Recipient email address.
        mask_pii: Whether to mask personally identifiable information.

    Returns:
        Recipient string suitable for logs or UI display.
    """
    return mask_email(email) if mask_pii else email
