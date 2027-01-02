import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

Partner = Literal["deon", "john"]

EVENT_TYPES = {
    "partnership_initialized",
    "account_opened",
    "venture_created",
    "venture_updated",
    "allocation_changed",
    "valuation_recorded",
    "transaction_posted",
    "transaction_verified",
    "approval_requested",
    "approval_decided",
    "policy_activated",
    "document_added",
    "splits_set",
    "account_updated",
}


class PartnershipCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    partner: Partner


class PartnershipJoin(BaseModel):
    partnership_id: str
    partner: Partner


class LedgerEvent(BaseModel):
    """A ledger event exactly as the app creates it. Extra fields are kept untouched."""

    model_config = {"extra": "allow"}

    id: str = Field(min_length=8, max_length=64)
    ts: str
    actor: Partner
    type: str

    @field_validator("type")
    @classmethod
    def known_type(cls, v: str) -> str:
        if v not in EVENT_TYPES:
            raise ValueError(f"Unknown event type: {v}")
        return v


class EventBatch(BaseModel):
    events: list[LedgerEvent] = Field(min_length=1, max_length=500)


class DepositPosted(BaseModel):
    ledger_tx_id: str = Field(min_length=1, max_length=80)


class StkRequest(BaseModel):
    partnership_id: str
    phone: str
    amount_kes: int = Field(gt=0, le=250000)
    target_account_id: str = Field(min_length=1, max_length=80)
    partner: Partner

    @field_validator("phone")
    @classmethod
    def kenyan_phone(cls, v: str) -> str:
        return normalise_phone(v)


def normalise_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]
    elif digits.startswith("7") or digits.startswith("1"):
        digits = "254" + digits if len(digits) == 9 else digits
    if not re.fullmatch(r"254[17]\d{8}", digits):
        raise ValueError("Enter a valid Kenyan mobile number, e.g. 0712 345 678")
    return digits


Json = dict[str, Any]
