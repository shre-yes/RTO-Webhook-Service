"""
main.py — FastAPI application entry point.

Endpoints:
  POST /webhook        — Receives RTO delivery failure events
  GET  /health         — Liveness probe (used by load balancers / ngrok health checks)
"""

import hashlib
import hmac
import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from models import RTOWebhookPayload, WebhookResponse
from telegram_notifier import TelegramNotificationError, send_rto_alert

#Logging setup

logging.basicConfig(
    stream=sys.stdout,
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger("rto_webhook")


#Lifespan: load settings once, fail loudly on missing env vars

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        from config import settings as cfg
        app.state.settings = cfg
        logger.info(
            "RTO Webhook Service started | log_level=%s retries=%d",
            cfg.log_level, cfg.max_retries,
        )
    except ValueError as exc:
        logger.critical("Startup failed: %s", exc)
        sys.exit(1)
    yield
    logger.info("RTO Webhook Service shutting down.")


#App

app = FastAPI(
    title="RTO Webhook → Telegram Notifier",
    description=(
        "Receives carrier delivery-failure webhook events and forwards "
        "structured RTO alerts to a Telegram channel."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


#Custom exception handlers

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Return a structured 422 with per-field error paths."""
    errors = [
        {"field": " → ".join(str(loc) for loc in err["loc"]), "message": err["msg"]}
        for err in exc.errors()
    ]
    logger.warning("Payload validation failed | path=%s errors=%s", request.url.path, errors)
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"status": "error", "detail": errors},
    )


#Helper: optional HMAC signature verification

def _verify_signature(body: bytes, signature_header: str | None, secret: str) -> bool:
    """
    Verify X-Webhook-Signature: sha256=<hex>
    Returns True if secret is empty (verification disabled) or signature matches.
    """
    if not secret:
        return True
    if not signature_header:
        return False
    try:
        algo, received_hex = signature_header.split("=", 1)
        if algo != "sha256":
            return False
        expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, received_hex)
    except Exception:
        return False


#Routes

@app.post(
    "/webhook",
    response_model=WebhookResponse,
    status_code=status.HTTP_200_OK,
    summary="Receive RTO delivery failure event",
    responses={
        200: {"description": "Alert delivered to Telegram"},
        401: {"description": "Invalid webhook signature"},
        422: {"description": "Payload validation error"},
        500: {"description": "Telegram delivery failed"},
    },
)
async def receive_webhook(payload: RTOWebhookPayload, request: Request):
    """
    1. Optionally verifies HMAC signature (X-Webhook-Signature header).
    2. Validates payload via Pydantic (automatic, returns 422 on failure).
    3. Sends a formatted RTO alert to Telegram.
    4. Returns 200 on success, 500 if Telegram delivery fails after retries.
    """
    cfg = request.app.state.settings

    # Step 1: Signature check (skip if WEBHOOK_SECRET not configured)
    if cfg.webhook_secret:
        raw_body = await request.body()
        sig_header = request.headers.get("X-Webhook-Signature")
        if not _verify_signature(raw_body, sig_header, cfg.webhook_secret):
            logger.warning("Signature mismatch | awb=%s", payload.awb)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing webhook signature.",
            )

    logger.info(
        "Webhook received | awb=%s client=%s reason=%s attempt=%d/%d value=%.0f",
        payload.awb, payload.client, payload.reason.value,
        payload.attempt, payload.max_attempts, payload.value,
    )

    # Step 2: Send Telegram notification
    try:
        await send_rto_alert(
            payload,
            bot_token=cfg.telegram_bot_token,
            chat_id=cfg.telegram_chat_id,
            max_retries=cfg.max_retries,
            retry_delay=cfg.retry_delay_seconds,
        )
    except TelegramNotificationError as exc:
        logger.error("Telegram delivery failed | awb=%s error=%s", payload.awb, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Notification delivery failed: {exc}",
        )

    return WebhookResponse(
        status="success",
        message="RTO alert delivered to Telegram.",
        awb=payload.awb,
    )

#Health check(Heartbeat)
@app.get("/health", include_in_schema=False)
async def health():
    """Simple liveness probe — returns 200 if the service is running."""
    return {"status": "ok", "service": "rto-webhook"}
