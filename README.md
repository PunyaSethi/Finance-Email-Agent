# Finance Credit Follow-Up Email Agent

## 1. Project Overview

This project is an AI-powered finance agent for overdue invoice follow-up. It reads invoice records from CSV or Excel, classifies each debtor into a follow-up stage, generates personalised tone-escalated emails with GPT-4o Mini, and sends them through either dry-run mode or SMTP. Records more than 30 days overdue are never emailed automatically; they are flagged for human/legal review. A Streamlit dashboard provides queue visibility, email previews, audit history, and escalation review.

## 2. Architecture Diagram

```text
CSV / Excel invoices
        |
        v
Pandas loader + Pydantic validation
        |
        v
Tone engine stage classifier
        |
        +--> Stage 5: legal review audit record
        |
        v
GPT-4o Mini JSON email generator
        |
        v
Dry-run logger or SMTP sender
        |
        v
SQLite audit log
        |
        v
Streamlit dashboard
```

## 3. Setup Instructions

```bash
git clone <your-repo-url>
cd finance_email_agent
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Fill in `.env` with your OpenAI and SMTP values. Keep `DRY_RUN=true` until SMTP, SPF, DKIM, and DMARC are verified.

## 4. Running the Agent

```bash
python __main__.py --file data/invoices.csv
python __main__.py --file data/invoices.csv --invoice INV-2025-003
python __main__.py --file data/invoices.csv --live --confirm
```

Flags:

| Flag | Purpose |
|---|---|
| `--file` | CSV or Excel input file path. Defaults to `data/invoices.csv`. |
| `--invoice` | Optional single invoice number to process. |
| `--live` | Sends live SMTP emails instead of dry-run previews. |
| `--confirm` | Required with `--live` to prevent accidental sends. |

## 5. Running the Dashboard

```bash
streamlit run ui/dashboard.py
```

Set `DASHBOARD_PASSWORD` in `.env` or in Streamlit secrets before exposing the dashboard.

## 6. Running Tests

```bash
pytest tests/ -v
```

## 7. Tech Stack & Decision Log

| Component | Choice | Rationale |
|---|---|---|
| LLM | `gpt-4o-mini` | Native JSON mode via `response_format`, low cost at $0.15/1M input tokens, fast latency, strong instruction-following for structured outputs, and sufficient context window for email generation. |
| Agent Framework | Custom orchestrator | The workflow is linear, auditable, and small enough that LangChain would add unnecessary surface area. |
| Data Layer | pandas + Pydantic | pandas handles CSV/Excel ingestion cleanly; Pydantic enforces field types, sanitisation, and invoice ID rules. |
| Email | smtplib + dry-run | `smtplib` is standard and transparent; dry-run mode prevents accidental sends during development. |
| UI | Streamlit | Fast operational dashboard with file upload, metrics, tabs, and audit previews. |
| Audit | SQLite + SQLAlchemy | SQLite is simple for local persistence; SQLAlchemy provides a structured schema and query layer. |

## 8. Tone Escalation Matrix

| Stage | Days Overdue | Tone | Key Message | CTA | Automation |
|---|---:|---|---|---|---|
| 1 | 1-7 | Warm & Friendly | Gentle reminder, assume oversight | Payment link | Generate email |
| 2 | 8-14 | Polite but Firm | Payment pending, request confirmation | Confirm payment date | Generate email |
| 3 | 15-21 | Formal & Serious | Escalating concern, mention credit impact | Respond within 48 hrs | Generate email |
| 4 | 22-30 | Stern & Urgent | Final reminder, mention legal escalation | Pay immediately | Generate email |
| 5 | 31+ | ESCALATED - Legal Review | Flag for legal/finance manager review | Human review required | No email generated |

## 9. Security Mitigations

| Risk | Mitigation |
|---|---|
| Prompt Injection | Invoice name fields are sanitised before prompt injection by stripping `<`, `>`, `{`, `}`, backticks, and newlines. Pydantic validators enforce `client_name <= 100`, `contact_person <= 100`, and invoice numbers matching `^INV-\d{4}-\d{3,6}$`. LLM output is constrained to structured JSON. |
| Data Privacy / PII | Production logs mask client emails as `r***@domain.com` through `mask_email`. Full email body is printed only in dry-run preview mode. Prompts exclude recipient email and include only the facts needed to write the reminder. `MASK_PII_IN_LOGS` is available in env settings. |
| API Key Exposure | Secrets load through `python-dotenv`; `.env` is ignored by git; `.env.example` contains only placeholders. `config.py` asserts the OpenAI placeholder key is not used. |
| Hallucination Risk | LLM output is parsed as JSON, validated with Pydantic, and post-checked. If the body omits the invoice number or source amount, `HallucinationError` is raised and generation retries once. |
| Unauthorised Access | Streamlit starts with a password check using `st.secrets` or `DASHBOARD_PASSWORD`. CLI live mode requires `--live --confirm`; dry-run is default. |
| Email Spoofing | Code validates that `SMTP_USER` domain matches `SENDER_DOMAIN` and never sets arbitrary reply-to headers. Configure SPF, DKIM, and DMARC for the sender domain before live use. |

## 10. Sample Output

Stage 1:

```text
Subject: Friendly Reminder - Invoice #INV-2025-001 | ₹25,000 Due

Hi Priya,

I hope you're doing well. This is a gentle reminder that Invoice #INV-2025-001 for ₹25,000 was due on 06 May 2026 and is now 5 days overdue.

If this has already been processed, please disregard this message. Otherwise, please complete payment using the secure invoice link at your earliest convenience.

Warm regards,
Finance Team
```

Stage 4:

```text
Subject: FINAL NOTICE - Invoice #INV-2025-008 - Immediate Action Required

Dear Farhan Ali,

This is our final automated communication regarding Invoice #INV-2025-008 for ₹155,000, which is now 26 days overdue.

Despite previous reminders, this payment remains unresolved. Failure to remit payment immediately may result in escalation to the legal and recovery team.

Regards,
Finance Recovery Team
```
## 11.🎬 Demo

*https://drive.google.com/file/d/105q2Inf6IDwge1U-AzvMmwhDLvSLD5e2/view?usp=sharing*

---

## 👨‍💻 Author

**Punya**
AI Systems & Engineering Enthusiast