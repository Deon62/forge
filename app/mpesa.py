"""M-Pesa STK push: PayHero first, Safaricom Daraja as the fallback."""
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
    try:
        r = httpx.get(f"{s.mpesa_base}/oauth/v1/generate", params={"grant_type": "client_credentials"}, headers={"Authorization": f"Basic {basic}"}, timeout=20)
    except httpx.HTTPError:
        raise HTTPException(502, "Could not reach M-Pesa")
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
        "CallBackURL": f"{s.base_url}/mpesa/callback/{s.callback_secret}",
        "AccountReference": reference[:12],
        "TransactionDesc": description[:13],
    }
    try:
        r = httpx.post(f"{s.mpesa_base}/mpesa/stkpush/v1/processrequest", json=body, headers={"Authorization": f"Bearer {access_token(s)}"}, timeout=30)
    except httpx.HTTPError:
        raise HTTPException(502, "Could not reach M-Pesa")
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


# ---------------------------------------------------------------- PayHero

PAYHERO = "https://backend.payhero.co.ke/api/v2"


def _payhero_auth(s: Settings) -> dict[str, str]:
    token = base64.b64encode(f"{s.payhero_username}:{s.payhero_password}".encode()).decode()
    return {"Authorization": f"Basic {token}", "Content-Type": "application/json"}


def payhero_phone(phone: str) -> str:
    """PayHero documents the local 07XXXXXXXX form."""
    return "0" + phone[3:] if phone.startswith("254") else phone


def payhero_stk_push(s: Settings, *, phone: str, amount: int, external_reference: str) -> dict[str, Any]:
    body = {
        "amount": amount,
        "phone_number": payhero_phone(phone),
        "channel_id": s.payhero_channel_id,
        "provider": "m-pesa",
        "external_reference": external_reference,
        "customer_name": "Forge",
        "callback_url": f"{s.base_url}/mpesa/payhero/{s.callback_secret}",
    }
    try:
        r = httpx.post(f"{PAYHERO}/payments", json=body, headers=_payhero_auth(s), timeout=30)
    except httpx.HTTPError:
        raise HTTPException(502, "Could not reach PayHero")
    data = r.json() if r.content else {}
    if r.status_code not in (200, 201) or not data.get("success") or not data.get("CheckoutRequestID"):
        raise HTTPException(502, data.get("error_message") or data.get("message") or "PayHero rejected the request")
    return {"CheckoutRequestID": data["CheckoutRequestID"], "reference": data.get("reference"), "CustomerMessage": "Check your phone and enter your M-Pesa PIN."}


def parse_payhero_callback(payload: dict[str, Any]) -> dict[str, Any]:
    """PayHero's callback: `status` is true when the payment completed, details sit under `response`."""
    resp = payload.get("response") or {}
    ok = payload.get("status") is True
    return {
        "deposit_id": resp.get("User_Reference"),
        "status": "success" if ok else "failed",
        "result_desc": None if ok else "The M-Pesa payment was not completed.",
        "mpesa_receipt": (resp.get("MPESA_Reference") or None) if ok else None,
        "paid_amount": resp.get("Amount") if ok else None,
    }


def payhero_status(s: Settings, reference: str) -> dict[str, Any] | None:
    """Asks PayHero directly, for when the callback never arrived. None when it can't tell."""
    try:
        r = httpx.get(f"{PAYHERO}/transaction-status", params={"reference": reference}, headers=_payhero_auth(s), timeout=15)
    except httpx.HTTPError:
        return None
    if r.status_code != 200:
        return None
    d = r.json()
    st = str(d.get("status", "")).upper()
    if st == "SUCCESS":
        return {"status": "success", "result_desc": None, "mpesa_receipt": d.get("provider_reference") or None, "paid_amount": d.get("amount")}
    if st == "FAILED":
        return {"status": "failed", "result_desc": "The M-Pesa payment was not completed.", "mpesa_receipt": None, "paid_amount": None}
    return None
