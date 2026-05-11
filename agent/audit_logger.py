"""SQLite audit logging for all email agent outcomes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

try:
    from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, Text, create_engine, insert, select
    from sqlalchemy.engine import Engine
except ModuleNotFoundError:
    Column = DateTime = Integer = MetaData = String = Table = Text = create_engine = insert = select = None
    Engine = Any

import sqlite3

from agent.config import (
    SEND_STATUS_DRY_RUN,
    SEND_STATUS_ESCALATED,
    SEND_STATUS_FAILED,
    SEND_STATUS_SENT,
)
from schemas.models import GeneratedEmail


class AuditLogger:
    """Persist and query audit records for generated emails."""

    def __init__(self, db_path: str):
        """Create the audit database and table if needed.

        Args:
            db_path: Path to the SQLite database file.
        """
        self.db_path = Path(db_path)
        if self.db_path.parent != Path("."):
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._use_sqlalchemy = create_engine is not None
        if self._use_sqlalchemy:
            self.engine: Engine = create_engine(f"sqlite:///{self.db_path}")
            self.metadata = MetaData()
            self.audit_table = Table(
                "audit_log",
                self.metadata,
                Column("id", Integer, primary_key=True, autoincrement=True),
                Column("invoice_no", String(32), nullable=False),
                Column("client_email", String(255), nullable=False),
                Column("subject", String(500), nullable=False),
                Column("body", Text, nullable=False),
                Column("stage", Integer, nullable=False),
                Column("tone_label", String(100), nullable=False),
                Column("timestamp", DateTime(timezone=True), nullable=False),
                Column("send_status", String(32), nullable=False),
                Column("error_message", Text, nullable=True),
            )
            self.metadata.create_all(self.engine)
        else:
            self._create_sqlite_table()

    def log(self, email: GeneratedEmail) -> None:
        """Insert a generated email outcome into the audit log.

        Args:
            email: GeneratedEmail outcome to persist.
        """
        payload = email.model_dump()
        if self._use_sqlalchemy:
            with self.engine.begin() as connection:
                connection.execute(insert(self.audit_table).values(**payload))
            return
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                INSERT INTO audit_log (
                    invoice_no, client_email, subject, body, stage, tone_label,
                    timestamp, send_status, error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    email.invoice_no,
                    email.client_email,
                    email.subject,
                    email.body,
                    email.stage,
                    email.tone_label,
                    email.timestamp.isoformat(),
                    email.send_status,
                    email.error_message,
                ),
            )

    def get_all(self) -> list[dict[str, Any]]:
        """Return every audit row.

        Returns:
            List of audit rows as dictionaries.
        """
        if self._use_sqlalchemy:
            with self.engine.connect() as connection:
                rows = connection.execute(select(self.audit_table)).mappings().all()
            return [dict(row) for row in rows]
        return self._sqlite_query("SELECT * FROM audit_log ORDER BY id")

    def get_by_status(self, status: str) -> list[dict[str, Any]]:
        """Return audit rows filtered by send status.

        Args:
            status: send_status value to filter by.

        Returns:
            List of matching audit rows.
        """
        if self._use_sqlalchemy:
            query = select(self.audit_table).where(self.audit_table.c.send_status == status)
            with self.engine.connect() as connection:
                rows = connection.execute(query).mappings().all()
            return [dict(row) for row in rows]
        return self._sqlite_query("SELECT * FROM audit_log WHERE send_status = ? ORDER BY id", (status,))

    def get_summary(self) -> dict[str, int]:
        """Return count summary by outcome status.

        Returns:
            Summary dictionary with sent, dry_run, escalated, failed, and total keys.
        """
        rows = self.get_all()
        summary = {
            SEND_STATUS_SENT: 0,
            SEND_STATUS_DRY_RUN: 0,
            SEND_STATUS_ESCALATED: 0,
            SEND_STATUS_FAILED: 0,
            "total": len(rows),
        }
        for row in rows:
            status = row.get("send_status")
            if status in summary:
                summary[status] += 1
        return summary

    def _create_sqlite_table(self) -> None:
        """Create audit table using sqlite3 fallback."""
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invoice_no TEXT NOT NULL,
                    client_email TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    body TEXT NOT NULL,
                    stage INTEGER NOT NULL,
                    tone_label TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    send_status TEXT NOT NULL,
                    error_message TEXT
                )
                """
            )

    def _sqlite_query(self, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        """Run a sqlite3 query and return dictionaries.

        Args:
            query: SQL query text.
            params: Query parameters.

        Returns:
            List of row dictionaries.
        """
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(query, params).fetchall()
        return [dict(row) for row in rows]
