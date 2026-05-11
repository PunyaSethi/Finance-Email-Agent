"""Command-line entry point for the finance email agent."""

from __future__ import annotations

import argparse

from agent.config import DEFAULT_DATA_PATH, settings
from agent.orchestrator import FinanceEmailAgent


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments.

    Returns:
        Parsed argparse namespace.
    """
    parser = argparse.ArgumentParser(description="Finance Credit Follow-Up Email Agent")
    parser.add_argument("--file", default=str(DEFAULT_DATA_PATH), help="Path to invoices CSV/Excel file")
    parser.add_argument("--invoice", help="Optional single invoice number to process")
    parser.add_argument("--live", action="store_true", help="Disable dry-run and send live SMTP emails")
    parser.add_argument("--confirm", action="store_true", help="Required confirmation flag for live mode")
    return parser.parse_args()


def main() -> None:
    """Run the CLI workflow."""
    args = parse_args()
    app_settings = settings.model_copy(update={"DRY_RUN": not args.live})
    if args.live and not args.confirm:
        raise SystemExit("Live mode requires --confirm. Dry-run mode remains the default.")

    agent = FinanceEmailAgent(app_settings)
    if args.invoice:
        result = agent.run_single(args.invoice, args.file)
        print(result.model_dump())
    else:
        results = agent.run(args.file)
        print(results)


if __name__ == "__main__":
    main()
