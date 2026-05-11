"""Tests for invoice data loading and validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent.data_loader import load_invoices
from schemas.models import InvoiceRecord


def write_csv(path: Path, rows: list[str]) -> None:
    """Write a temporary invoice CSV for tests.

    Args:
        path: CSV path to write.
        rows: CSV data rows excluding the header.

    Returns:
        None.
    """
    header = (
        "invoice_no,client_name,client_email,amount_inr,due_date,days_overdue,"
        "follow_up_count,contact_person,payment_link_suffix,paid\n"
    )
    path.write_text(header + "\n".join(rows), encoding="utf-8")


def test_valid_csv_loads_records(tmp_path: Path) -> None:
    """Load a valid CSV into InvoiceRecord objects.

    Args:
        tmp_path: Pytest temporary directory.

    Returns:
        None.
    """
    csv_path = tmp_path / "invoices.csv"
    write_csv(
        csv_path,
        ["INV-2025-101,Acme India,ap@acme.in,75000,2026-05-01,10,1,Priya Rao,INV-2025-101,false"],
    )
    records = load_invoices(str(csv_path))
    assert len(records) == 1
    assert isinstance(records[0], InvoiceRecord)


def test_paid_invoices_are_filtered(tmp_path: Path) -> None:
    """Filter paid invoices out of the queue.

    Args:
        tmp_path: Pytest temporary directory.

    Returns:
        None.
    """
    csv_path = tmp_path / "invoices.csv"
    write_csv(
        csv_path,
        [
            "INV-2025-102,Acme India,ap@acme.in,75000,2026-05-01,10,1,Priya Rao,INV-2025-102,true",
            "INV-2025-103,Delta India,ap@delta.in,85000,2026-05-01,11,1,Rahul Das,INV-2025-103,false",
        ],
    )
    records = load_invoices(str(csv_path))
    assert [record.invoice_no for record in records] == ["INV-2025-103"]


def test_missing_invoice_no_is_skipped(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Skip rows where invoice_no fails validation.

    Args:
        tmp_path: Pytest temporary directory.
        caplog: Pytest log capture fixture.

    Returns:
        None.
    """
    csv_path = tmp_path / "invoices.csv"
    write_csv(csv_path, [",Acme India,ap@acme.in,75000,2026-05-01,10,1,Priya Rao,INV-2025-104,false"])
    records = load_invoices(str(csv_path))
    assert records == []
    assert "Skipping invalid invoice row" in caplog.text


def test_file_not_found_raises_descriptive_error() -> None:
    """Raise FileNotFoundError for missing invoice files.

    Args:
        None.

    Returns:
        None.
    """
    with pytest.raises(FileNotFoundError, match="Invoice file not found"):
        load_invoices("missing.csv")


def test_stage_assigned_to_each_loaded_record(tmp_path: Path) -> None:
    """Assign escalation stages during loading.

    Args:
        tmp_path: Pytest temporary directory.

    Returns:
        None.
    """
    csv_path = tmp_path / "invoices.csv"
    write_csv(
        csv_path,
        [
            "INV-2025-105,Acme India,ap@acme.in,75000,2026-05-01,3,1,Priya Rao,INV-2025-105,false",
            "INV-2025-106,Delta India,ap@delta.in,85000,2026-05-01,35,1,Rahul Das,INV-2025-106,false",
        ],
    )
    records = load_invoices(str(csv_path))
    assert [record.stage for record in records] == [1, 5]
