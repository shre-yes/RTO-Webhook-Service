"""
config.py — centralised settings loaded from environment variables.
Fails loudly at startup if required values are missing.
"""

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    telegram_chat_id: str
    webhook_secret: str          # Optional but recommended: shared secret from carrier
    max_retries: int
    retry_delay_seconds: float
    log_level: str


def load_settings() -> Settings:
    """Read config from environment. Raises ValueError for missing required vars."""
    missing = []

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id   = os.getenv("TELEGRAM_CHAT_ID", "")

    if not bot_token:
        missing.append("TELEGRAM_BOT_TOKEN")
    if not chat_id:
        missing.append("TELEGRAM_CHAT_ID")

    if missing:
        raise ValueError(
            f"Missing required environment variables: {', '.join(missing)}\n"
            "Copy .env.example → .env and fill in the values."
        )

    return Settings(
        telegram_bot_token=bot_token,
        telegram_chat_id=chat_id,
        webhook_secret=os.getenv("WEBHOOK_SECRET", ""),
        max_retries=int(os.getenv("MAX_RETRIES", "3")),
        retry_delay_seconds=float(os.getenv("RETRY_DELAY_SECONDS", "1.5")),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
    )


settings = load_settings()