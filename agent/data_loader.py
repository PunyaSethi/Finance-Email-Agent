"""CSV and Excel ingestion for overdue invoice records."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterable

import pandas as pd
from pydantic import ValidationError

from agent.tone_engine import classify_stage
from schemas.models import InvoiceRecord

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = {
    "invoice_no",
    "client_name",
    "client_email",
    "amount_inr",
    "due_date",
    "days_overdue",
    "follow_up_count",
    "contact_person",
    "payment_link_suffix",
}


def _read_dataframe(filepath: Path) -> pd.DataFrame:
    """Read a CSV or Excel file into a pandas DataFrame.

    Args:
        filepath: Source invoice file path.

    Returns:
        Loaded pandas DataFrame.

    Raises:
        FileNotFoundError: If the source file does not exist.
        ValueError: If the file type is unsupported.
    """
    if not filepath.exists():
        raise FileNotFoundError(f"Invoice file not found: {filepath}")
    if filepath.suffix.lower() == ".csv":
        return pd.read_csv(filepath)
    if filepath.suffix.lower() in {".xlsx", ".xls"}:
        return pd.read_excel(filepath)
    raise ValueError(f"Unsupported invoice file type: {filepath.suffix}")


def _missing_required_columns(columns: Iterable[str]) -> list[str]:
    """Return missing required invoice columns.

    Args:
        columns: DataFrame columns present in the source file.

    Returns:
        Sorted list of missing column names.
    """
    return sorted(REQUIRED_COLUMNS.difference(set(columns)))


def load_invoices(filepath: str) -> list[InvoiceRecord]:
    """Load, filter, validate, and classify invoices from CSV or Excel.

    Args:
        filepath: Path to a CSV or Excel invoice source file.

    Returns:
        List of validated unpaid overdue invoice records.

    Raises:
        FileNotFoundError: If the source file is missing.
        ValueError: If required columns are absent or the file type is unsupported.
    """
    path = Path(filepath)
    dataframe = _read_dataframe(path)
    missing = _missing_required_columns(dataframe.columns)
    if missing:
        raise ValueError(f"Invoice file is missing required columns: {', '.join(missing)}")

    if "paid" in dataframe.columns:
        paid_series = dataframe["paid"].fillna(False).astype(str).str.lower().isin({"true", "1", "yes", "paid"})
        dataframe = dataframe[~paid_series]

    dataframe = dataframe[dataframe["days_overdue"].fillna(0).astype(int) >= 1]

    records: list[InvoiceRecord] = []
    for index, row in dataframe.iterrows():
        payload = row.to_dict()
        payload["stage"] = classify_stage(int(payload["days_overdue"]))
        try:
            records.append(InvoiceRecord.model_validate(payload))
        except ValidationError as exc:
            logger.warning("Skipping invalid invoice row %s: %s", index + 1, exc)
    return records
