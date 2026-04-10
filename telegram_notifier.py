"""
telegram_notifier.py — sends RTO alerts to a Telegram chat via Bot API.
"""
import asyncio
import logging
from typing import Optional
import httpx
from models import RTOWebhookPayload

logger = logging.getLogger(__name__)

TELEGRAM_API_BASE = "https://api.telegram.org"

# Escape special characters
_MDV2_SPECIAL = r"\_*[]()~`>#+-=|{}.!"


def _escape_mdv2(text: str) -> str:
    """Escape all MarkdownV2 special characters."""
    for ch in _MDV2_SPECIAL:
        text = text.replace(ch, f"\\{ch}")
    return text


def build_message(payload: RTOWebhookPayload) -> str:
    """
    Formats an RTO alert in Telegram MarkdownV2.
    """
    value_fmt = f"₹{payload.value:,.0f}"

    # Escape dynamic strings individually before embedding
    awb    = _escape_mdv2(payload.awb)
    client = _escape_mdv2(payload.client)
    value  = _escape_mdv2(value_fmt)
    reason = _escape_mdv2(payload.reason_label)
    city_line = (
        f"\n   📍 City: {_escape_mdv2(payload.city)}"
        if payload.city else ""
    )

    if payload.is_final_attempt:
        action = "🚨 *Final attempt reached* — initiate RTO return\\-to\\-shelf now\\."
    else:
        action = "📋 Action needed: Schedule re\\-attempt or return to shelf\\."

    return (
        f"📦 *RTO Initiated* — AWB `{awb}` \\({client} \\| {value}\\)\n"
        f"   Reason: {reason} \\(Attempt {payload.attempt}/{payload.max_attempts}\\)"
        f"{city_line}\n"
        f"   {action}"
    )


class TelegramNotificationError(Exception):
    """Raised when the Telegram API call fails after all retries."""

async def send_rto_alert(
    payload: RTOWebhookPayload,
    *,
    bot_token: str,
    chat_id: str,
    max_retries: int = 3,
    retry_delay: float = 1.5,
) -> None:
    """
    Send an RTO alert to a Telegram chat.

    Args:
        payload:      The validated webhook payload.
        bot_token:    Telegram Bot API token.
        chat_id:      Target chat/channel ID (e.g. "-1001234567890").
        max_retries:  How many times to retry on transient errors.
        retry_delay:  Base delay in seconds (doubles each attempt).

    Raises:
        TelegramNotificationError: on permanent failure.
    """
    message = build_message(payload)
    url = f"{TELEGRAM_API_BASE}/bot{bot_token}/sendMessage"
    body = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "MarkdownV2",
    }

    last_error: Optional[Exception] = None

    async with httpx.AsyncClient(timeout=10.0) as client:
        for attempt in range(1, max_retries + 1):
            try:
                resp = await client.post(url, json=body)
                data = resp.json()

                if resp.status_code == 200 and data.get("ok"):
                    logger.info(
                        "Telegram alert sent | awb=%s attempt=%d/%d",
                        payload.awb, attempt, max_retries,
                    )
                    return

                # Permanent client errors — don't retry
                if resp.status_code in (400, 401, 403):
                    desc = data.get("description", resp.text)
                    raise TelegramNotificationError(
                        f"Telegram permanent error {resp.status_code}: {desc}"
                    )

                # Rate-limited or server error — retry after back-off
                logger.warning(
                    "Telegram transient error %d (attempt %d/%d): %s",
                    resp.status_code, attempt, max_retries, data.get("description"),
                )
                last_error = TelegramNotificationError(
                    f"HTTP {resp.status_code}: {data.get('description')}"
                )

            except httpx.RequestError as exc:
                logger.warning(
                    "Telegram network error (attempt %d/%d): %s",
                    attempt, max_retries, exc,
                )
                last_error = TelegramNotificationError(f"Network error: {exc}")

            if attempt < max_retries:
                wait = retry_delay * (2 ** (attempt - 1))   # exponential back-off
                logger.info("Retrying in %.1fs…", wait)
                await asyncio.sleep(wait)

    raise TelegramNotificationError(
        f"Failed to deliver Telegram alert after {max_retries} attempts. "
        f"Last error: {last_error}"
    ) from last_error
