"""
models.py — Pydantic schemas for incoming webhook payloads.
"""
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class FailureReason(str, Enum):
    """Carrier-defined reason codes for delivery failure."""
    CUSTOMER_UNAVAILABLE  = "customer_unavailable"
    WRONG_ADDRESS         = "wrong_address"
    REFUSED_DELIVERY      = "refused_delivery"
    ACCESS_ISSUE          = "access_issue"
    DAMAGED_IN_TRANSIT    = "damaged_in_transit"
    WEATHER_DISRUPTION    = "weather_disruption"
    OTHER                 = "other"


# Human-readable labels for Telegram message formatting
REASON_LABELS: dict[str, str] = {
    FailureReason.CUSTOMER_UNAVAILABLE: "Customer unavailable",
    FailureReason.WRONG_ADDRESS:        "Wrong address",
    FailureReason.REFUSED_DELIVERY:     "Refused delivery",
    FailureReason.ACCESS_ISSUE:         "Access issue at location",
    FailureReason.DAMAGED_IN_TRANSIT:   "Damaged in transit",
    FailureReason.WEATHER_DISRUPTION:   "Weather disruption",
    FailureReason.OTHER:                "Other / unspecified",
}


class RTOWebhookPayload(BaseModel):
    """
    Carrier-pushed payload for a failed delivery / RTO event.

    Example:
        {
          "awb": "FX2948201",
          "reason": "customer_unavailable",
          "attempt": 2,
          "client": "BoAt",
          "value": 3200
        }
    """

    awb: str = Field(
        ...,
        min_length=4,
        max_length=40,
        description="Airway bill / tracking number",
        examples=["FX2948201"],
    )

    reason: FailureReason = Field(
        ...,
        description="Carrier-defined failure reason code",
    )

    attempt: int = Field(
        ...,
        ge=1,
        le=5,
        description="Delivery attempt number (1-indexed)",
    )

    client: str = Field(
        ...,
        min_length=1,
        max_length=80,
        description="Client / brand name for the shipment",
        examples=["BoAt"],
    )

    value: float = Field(
        ...,
        gt=0,
        description="Declared shipment value in INR",
        examples=[3200.0],
    )

    # Optional enrichment fields carriers may include
    city: Optional[str]   = Field(None, max_length=60, description="Last-mile city")
    pincode: Optional[str] = Field(None, max_length=10, description="Delivery pincode")
    max_attempts: int      = Field(3, ge=1, le=5, description="Max attempts configured")

    @field_validator("awb")
    @classmethod
    def awb_uppercase(cls, v: str) -> str:
        """Normalise AWB to uppercase for consistent deduplication downstream."""
        return v.strip().upper()

    @field_validator("client")
    @classmethod
    def client_strip(cls, v: str) -> str:
        return v.strip()

    @property
    def reason_label(self) -> str:
        return REASON_LABELS.get(self.reason, self.reason.value.replace("_", " ").title())

    @property
    def is_final_attempt(self) -> bool:
        return self.attempt >= self.max_attempts


class WebhookResponse(BaseModel):
    """Standard envelope returned by POST /webhook."""
    status: str
    message: str
    awb: Optional[str] = None
