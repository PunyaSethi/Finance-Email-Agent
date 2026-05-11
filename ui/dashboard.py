"""Streamlit dashboard for the Finance Credit Follow-Up Agent."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from agent.audit_logger import AuditLogger
from agent.config import DEFAULT_DATA_PATH, SEND_STATUS_ESCALATED, settings
from agent.orchestrator import FinanceEmailAgent

STATUS_COLORS = {
    "sent": "background-color: #d9fbe8; color: #0f5132",
    "dry_run": "background-color: #dbeafe; color: #1e3a8a",
    "escalated": "background-color: #fee2e2; color: #7f1d1d",
    "failed": "background-color: #f3f4f6; color: #111827",
}

STAGE_BADGE_COLORS = {
    1: "#15803d",
    2: "#1d4ed8",
    3: "#c2410c",
    4: "#b91c1c",
    5: "#7f1d1d",
}


def check_password() -> bool:
    """Gate the dashboard behind a simple password check.

    Returns:
        True when the user has provided the configured password, otherwise False.
    """
    try:
        expected = st.secrets.get("DASHBOARD_PASSWORD", settings.DASHBOARD_PASSWORD)
    except StreamlitSecretNotFoundError:
        expected = settings.DASHBOARD_PASSWORD
    if st.session_state.get("authenticated"):
        return True
    st.title("Finance Credit Follow-Up Agent")
    password = st.text_input("Dashboard password", type="password")
    if st.button("Sign in"):
        if password == expected:
            st.session_state["authenticated"] = True
            st.rerun()
        st.error("Invalid password")
    return False


def save_upload(uploaded_file: Any) -> Path:
    """Persist an uploaded file to a temporary path.

    Args:
        uploaded_file: Streamlit uploaded file object.

    Returns:
        Temporary file path preserving the uploaded extension.
    """
    suffix = Path(uploaded_file.name).suffix
    temp_path = Path(tempfile.gettempdir()) / f"finance_email_agent_upload{suffix}"
    temp_path.write_bytes(uploaded_file.getbuffer())
    return temp_path


def load_sample_data(path: Path) -> pd.DataFrame:
    """Load sample invoice data for dashboard display.

    Args:
        path: CSV or Excel source path.

    Returns:
        Loaded invoice DataFrame.
    """
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path)
    return pd.read_excel(path)


def style_status(value: str) -> str:
    """Return a CSS style for a send status cell.

    Args:
        value: send_status cell value.

    Returns:
        CSS style string.
    """
    return STATUS_COLORS.get(str(value), "")


def render_stage_badge(stage: int, tone_label: str) -> None:
    """Render a colored stage badge.

    Args:
        stage: Escalation stage number.
        tone_label: Human-readable stage tone.
    """
    color = STAGE_BADGE_COLORS.get(stage, "#374151")
    st.markdown(
        f"<span style='background:{color};color:white;padding:4px 10px;border-radius:6px;'>"
        f"Stage {stage}: {tone_label}</span>",
        unsafe_allow_html=True,
    )


def dataframe_from_audit(logger: AuditLogger) -> pd.DataFrame:
    """Read audit rows as a DataFrame.

    Args:
        logger: Audit logger instance.

    Returns:
        Audit log DataFrame.
    """
    rows = logger.get_all()
    return pd.DataFrame(rows)


def main() -> None:
    """Render the Streamlit dashboard."""
    st.set_page_config(page_title="Finance Credit Follow-Up Agent", layout="wide")
    if not check_password():
        st.stop()

    st.title("Finance Credit Follow-Up Agent")
    st.caption("AI-powered payment recovery")

    with st.sidebar:
        uploaded_file = st.file_uploader("Invoice file", type=["csv", "xlsx", "xls"])
        dry_run = st.toggle("Dry Run", value=True)
        if not dry_run:
            st.warning("Warning: Live Mode - emails will be sent!")
        run_agent = st.button("Run Agent", type="primary")

    data_path = save_upload(uploaded_file) if uploaded_file else Path(DEFAULT_DATA_PATH)
    app_settings = settings.model_copy(update={"DRY_RUN": dry_run})
    audit_logger = AuditLogger(app_settings.DB_PATH)

    if run_agent:
        with st.spinner("Processing invoices..."):
            agent = FinanceEmailAgent(app_settings)
            st.session_state["last_summary"] = agent.run(str(data_path))
        st.success("Agent run complete")

    audit_df = dataframe_from_audit(audit_logger)
    summary = st.session_state.get("last_summary", audit_logger.get_summary())

    total_processed = summary.get("processed", summary.get("total", 0))
    sent_or_dry = summary.get("sent", 0) + summary.get("dry_run", 0)
    metric_cols = st.columns(4)
    metric_cols[0].metric("Total Processed", total_processed)
    metric_cols[1].metric("Emails Sent/Dry-Run", sent_or_dry)
    metric_cols[2].metric("Escalated (Legal)", summary.get("escalated", 0))
    metric_cols[3].metric("Failed", summary.get("failed", 0))

    st.caption("Run the agent from the sidebar to refresh results.")

    tabs = st.tabs(["All Records", "Escalated (Legal Review)", "Email Preview", "Audit Log", "Sample Data"])

    with tabs[0]:
        if audit_df.empty:
            st.info("No audit records yet.")
        else:
            styled = audit_df.style.map(style_status, subset=["send_status"])
            st.dataframe(styled, use_container_width=True)

    with tabs[1]:
        st.warning("Warning: These records require immediate human review")
        escalated_df = audit_df[audit_df["stage"] == 5] if not audit_df.empty else pd.DataFrame()
        if escalated_df.empty:
            st.info("No escalated records.")
        else:
            for _, record in escalated_df.iterrows():
                with st.expander(f"{record['invoice_no']} - {record['client_email']}"):
                    st.write(record.to_dict())

    with tabs[2]:
        if audit_df.empty:
            st.info("No processed invoices available.")
        else:
            invoice_options = audit_df["invoice_no"].tolist()
            selected_invoice = st.selectbox("Processed invoice", invoice_options)
            selected = audit_df[audit_df["invoice_no"] == selected_invoice].iloc[-1]
            render_stage_badge(int(selected["stage"]), str(selected["tone_label"]))
            st.subheader(selected["subject"])
            st.text(selected["body"])

    with tabs[3]:
        if audit_df.empty:
            st.info("No audit records yet.")
        else:
            st.dataframe(audit_df, use_container_width=True)
            csv_bytes = audit_df.to_csv(index=False).encode("utf-8")
            st.download_button("Download CSV", csv_bytes, file_name="audit_log.csv", mime="text/csv")

    with tabs[4]:
        sample_df = load_sample_data(data_path)
        st.dataframe(sample_df.head(5), use_container_width=True)
        st.table(
            pd.DataFrame(
                [
                    {"Column": "invoice_no", "Description": "Internal invoice identifier"},
                    {"Column": "client_name", "Description": "Debtor company name"},
                    {"Column": "client_email", "Description": "Accounts payable recipient"},
                    {"Column": "amount_inr", "Description": "Outstanding invoice amount in INR"},
                    {"Column": "due_date", "Description": "Original invoice due date"},
                    {"Column": "days_overdue", "Description": "Days past due date"},
                    {"Column": "follow_up_count", "Description": "Previous reminder count"},
                    {"Column": "contact_person", "Description": "Named finance contact"},
                    {"Column": "payment_link_suffix", "Description": "Payment portal URL suffix"},
                ]
            )
        )


if __name__ == "__main__":
    main()
