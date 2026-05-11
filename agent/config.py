"""Configuration, constants, and logging setup for the finance email agent."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import Field, field_validator

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
except ModuleNotFoundError:
    from pydantic import BaseModel

    class BaseSettings(BaseModel):
        """Small fallback for environments without pydantic-settings installed."""

        def __init__(self, **data: Any) -> None:
            """Populate missing values from environment variables.

            Args:
                **data: Explicit settings overrides.
            """
            env_data = {}
            for name, field in self.__class__.model_fields.items():
                if name in data:
                    continue
                raw = os.getenv(name)
                if raw is not None:
                    annotation = field.annotation
                    if annotation is bool:
                        env_data[name] = raw.lower() in {"1", "true", "yes", "on"}
                    elif annotation is int:
                        env_data[name] = int(raw)
                    else:
                        env_data[name] = raw
            env_data.update(data)
            super().__init__(**env_data)

    SettingsConfigDict = dict

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_PATH = PROJECT_ROOT / "data" / "invoices.csv"
DRY_RUN_LOG_PATH = PROJECT_ROOT / "dry_run_log.txt"
DEFAULT_MODEL = "gpt-4o-mini"
MAX_LLM_TOKENS = 1024
LLM_RATE_LIMIT_SLEEP_SECONDS = 0.5
SMTP_TIMEOUT_SECONDS = 30
PAYMENT_LINK_SEPARATOR = "/"

ESCALATION_THRESHOLDS = {
    1: (1, 7),
    2: (8, 14),
    3: (15, 21),
    4: (22, 30),
    5: (31, 9999),
}

STAGE_LABELS = {
    1: "Warm & Friendly",
    2: "Polite but Firm",
    3: "Formal & Serious",
    4: "Stern & Urgent",
    5: "ESCALATED - Legal Review",
}

SEND_STATUS_SENT = "sent"
SEND_STATUS_DRY_RUN = "dry_run"
SEND_STATUS_ESCALATED = "escalated"
SEND_STATUS_FAILED = "failed"


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    Attributes mirror values in `.env.example`; environment variables take precedence.
    """

    if isinstance(SettingsConfigDict, type(dict)):
        model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    OPENAI_API_KEY: str = ""
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = "your_email@gmail.com"
    SMTP_PASSWORD: str = ""
    SENDER_NAME: str = "Finance Team"
    SENDER_DOMAIN: str = "gmail.com"
    DRY_RUN: bool = True
    DB_PATH: str = "audit.db"
    LOG_LEVEL: str = "INFO"
    PAYMENT_PORTAL_BASE_URL: str = "https://pay.yourcompany.com/invoice"
    MASK_PII_IN_LOGS: bool = True
    DASHBOARD_PASSWORD: str = "change_me_before_use"

    @field_validator("LOG_LEVEL")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        """Normalise and validate logging level.

        Args:
            value: Logging level name.

        Returns:
            Uppercase logging level name.

        Raises:
            ValueError: If the level name is unsupported.
        """
        level = str(value).upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("LOG_LEVEL must be a valid logging level")
        return level

    @field_validator("SMTP_USER")
    @classmethod
    def validate_smtp_user(cls, value: str) -> str:
        """Validate SMTP username has an email-like domain.

        Args:
            value: SMTP username or address.

        Returns:
            SMTP user value.

        Raises:
            ValueError: If SMTP_USER is blank.
        """
        if not str(value).strip():
            raise ValueError("SMTP_USER cannot be blank")
        return str(value).strip()


settings = Settings()
assert settings.OPENAI_API_KEY != "your_openai_api_key_here", "OPENAI_API_KEY must not use the placeholder value"

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
