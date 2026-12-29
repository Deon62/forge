import pytest
from pydantic import ValidationError

from app import mpesa
from app.schemas import EventBatch, StkRequest, normalise_phone


def test_phone_normalisation():
    assert normalise_phone("0712 345 678") == "254712345678"
    assert normalise_phone("+254 112 345 678") == "254112345678"
    assert normalise_phone("712345678") == "254712345678"
    with pytest.raises(ValueError):
        normalise_phone("12345")


def test_stk_password_is_base64_of_shortcode_passkey_timestamp():
    assert mpesa.password("174379", "key", "20260101000000") == "MTc0Mzc5a2V5MjAyNjAxMDEwMDAwMDA="


def test_parse_successful_callback():
    p = mpesa.parse_callback({"Body": {"stkCallback": {"MerchantRequestID": "m", "CheckoutRequestID": "c", "ResultCode": 0, "ResultDesc": "ok",
        "CallbackMetadata": {"Item": [{"Name": "Amount", "Value": 1000}, {"Name": "MpesaReceiptNumber", "Value": "QGH7X2K9LM"}, {"Name": "PhoneNumber", "Value": 254712345678}]}}}})
    assert p["status"] == "success" and p["mpesa_receipt"] == "QGH7X2K9LM" and p["paid_amount"] == 1000 and p["paid_phone"] == "254712345678"


def test_parse_cancelled_callback():
    p = mpesa.parse_callback({"Body": {"stkCallback": {"CheckoutRequestID": "c", "ResultCode": 1032, "ResultDesc": "cancelled"}}})
    assert p["status"] == "cancelled" and p["mpesa_receipt"] is None


def test_event_validation():
    ok = {"id": "abcdefgh1234", "ts": "2026-01-01T00:00:00Z", "actor": "john", "type": "transaction_posted", "tx": {"a": 1}}
    assert EventBatch(events=[ok]).events[0].model_dump()["tx"] == {"a": 1}
    with pytest.raises(ValidationError):
        EventBatch(events=[{**ok, "type": "drop_table"}])
    with pytest.raises(ValidationError):
        EventBatch(events=[{**ok, "actor": "mallory"}])


def test_stk_request_rejects_bad_phone():
    with pytest.raises(ValidationError):
        StkRequest(partnership_id="x", phone="abc", amount_kes=100, target_account_id="fin:1", partner="john")
