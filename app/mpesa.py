"""Safaricom Daraja (M-Pesa Express / STK push) helpers."""
import base64
import time
from datetime import datetime
from typing import Any

import httpx
from fastapi import HTTPException

from .config import Settings

_token: tuple[str, float] | None = None


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d%H%M%S")


def password(shortcode: str, passkey: str, ts: str) -> str:
    return base64.b64encode(f"{shortcode}{passkey}{ts}".encode()).decode()


def access_token(s: Settings) -> str:
    global _token
    if _token and _token[1] > time.time():
        return _token[0]
    basic = base64.b64encode(f"{s.mpesa_consumer_key}:{s.mpesa_consumer_secret}".encode()).decode()
    r = httpx.get(f"{s.mpesa_base}/oauth/v1/generate", params={"grant_type": "client_credentials"}, headers={"Authorization": f"Basic {basic}"}, timeout=20)
    if r.status_code != 200:
        raise HTTPException(502, "M-Pesa authentication failed")
    data = r.json()
    _token = (data["access_token"], time.time() + int(data.get("expires_in", 3599)) - 60)
    return _token[0]


def stk_push(s: Settings, *, phone: str, amount: int, reference: str, description: str) -> dict[str, Any]:
    ts = timestamp()
    body = {
        "BusinessShortCode": s.mpesa_shortcode,
        "Password": password(s.mpesa_shortcode, s.mpesa_passkey, ts),
        "Timestamp": ts,
        "TransactionType": "CustomerPayBillOnline",
        "Amount": amount,
        "PartyA": phone,
        "PartyB": s.mpesa_shortcode,
        "PhoneNumber": phone,
        "CallBackURL": f"{s.public_base_url.rstrip('/')}/mpesa/callback/{s.mpesa_callback_secret}",
        "AccountReference": reference[:12],
        "TransactionDesc": description[:13],
    }
    r = httpx.post(f"{s.mpesa_base}/mpesa/stkpush/v1/processrequest", json=body, headers={"Authorization": f"Bearer {access_token(s)}"}, timeout=30)
    data = r.json() if r.content else {}
    if r.status_code != 200 or data.get("ResponseCode") != "0":
        raise HTTPException(502, data.get("errorMessage") or data.get("ResponseDescription") or "M-Pesa rejected the request")
    return data


def parse_callback(payload: dict[str, Any]) -> dict[str, Any]:
    """Flattens Safaricom's nested callback into the fields we store."""
    cb = (payload.get("Body") or {}).get("stkCallback") or {}
    items = {i.get("Name"): i.get("Value") for i in (cb.get("CallbackMetadata") or {}).get("Item", [])}
    code = cb.get("ResultCode")
    status = "success" if code == 0 else "cancelled" if code == 1032 else "failed"
    return {
        "checkout_request_id": cb.get("CheckoutRequestID"),
        "merchant_request_id": cb.get("MerchantRequestID"),
        "status": status,
        "result_desc": cb.get("ResultDesc"),
        "mpesa_receipt": items.get("MpesaReceiptNumber"),
        "paid_amount": items.get("Amount"),
        "paid_phone": str(items["PhoneNumber"]) if items.get("PhoneNumber") is not None else None,
    }
