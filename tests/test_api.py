from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_protected_routes_need_a_token():
    assert client.get("/me").status_code == 401
    assert client.post("/mpesa/stkpush", json={}).status_code in (401, 422)


def test_deposit_routes_need_a_token():
    assert client.get("/mpesa/deposits/abc").status_code == 401
    assert client.post("/mpesa/deposits/abc/posted", json={"ledger_tx_id": "x"}).status_code in (401, 422)


def test_callback_rejects_wrong_secret():
    assert client.post("/mpesa/callback/not-the-secret", json={}).status_code == 404


# --- account emails and password reset ---
from app import emails  # noqa: E402
from app.config import Settings  # noqa: E402


def _settings(**kw):
    return Settings(public_base_url="https://forge.example", resend_api_key="re_test", **kw)


def test_reset_email_has_logo_link_and_escapes_the_name():
    subject, body = emails.reset_password(_settings(), name="<b>Dion</b>", link="https://x.test/verify?token=a&b=c")
    assert "Reset" in subject
    assert "https://forge.example/static/logo-white.png" in body
    assert "&lt;b&gt;Dion&lt;/b&gt;" in body and "<b>Dion</b>" not in body
    assert 'href="https://x.test/verify?token=a&amp;b=c"' in body


def test_password_changed_email():
    _, body = emails.password_changed(_settings(), name="John", when="02 Jan 2027, 10:00 UTC")
    assert "02 Jan 2027" in body and "Hi John" in body


def test_send_without_a_key_is_a_quiet_no():
    assert emails.send(Settings(), "a@b.co", "s", "<p>x</p>") is False


def test_send_posts_to_resend(monkeypatch):
    seen = {}

    class R:
        status_code = 200
        text = ""

    def fake_post(url, headers, json, timeout):
        seen.update(url=url, auth=headers["Authorization"], body=json)
        return R()

    monkeypatch.setattr(emails.httpx, "post", fake_post)
    assert emails.send(_settings(), "a@b.co", "Hi", "<p>x</p>") is True
    assert seen["url"] == "https://api.resend.com/emails" and seen["auth"] == "Bearer re_test"
    assert seen["body"]["to"] == ["a@b.co"] and "onboarding@resend.dev" in seen["body"]["from"]


def test_forgot_always_answers_the_same_and_rate_limits():
    r = client.post("/auth/forgot", json={"email": "nobody@example.com"})
    assert r.status_code == 202 and "If that email" in r.json()["message"]
    assert client.post("/auth/forgot", json={"email": "nobody@example.com"}).status_code == 429
    assert client.post("/auth/forgot", json={"email": "not-an-email"}).status_code == 422


def test_reset_page_and_logo_are_served():
    page = client.get("/auth/reset")
    assert page.status_code == 200 and "Choose a new password" in page.text and "supabase.co" in page.text
    assert client.get("/static/logo-white.png").headers["content-type"] == "image/png"


def test_password_changed_needs_a_token():
    assert client.post("/auth/password-changed").status_code == 401


# --- PayHero fallback ---
from app import mpesa as mpesa_mod  # noqa: E402
from fastapi import HTTPException  # noqa: E402


def test_payhero_phone_and_callback_parsing():
    assert mpesa_mod.payhero_phone("254712345678") == "0712345678"
    ok = mpesa_mod.parse_payhero_callback({"status": True, "response": {"User_Reference": "dep1", "MPESA_Reference": "UL8PB50OHA", "Amount": 1000}})
    assert ok == {"deposit_id": "dep1", "status": "success", "result_desc": None, "mpesa_receipt": "UL8PB50OHA", "paid_amount": 1000}
    bad = mpesa_mod.parse_payhero_callback({"status": False, "response": {"User_Reference": "dep2", "MPESA_Reference": ""}})
    assert bad["status"] == "failed" and bad["mpesa_receipt"] is None


def test_payhero_push_sends_the_documented_body(monkeypatch):
    seen = {}

    class R:
        status_code = 201
        content = b"x"

        def json(self):
            return {"success": True, "status": "QUEUED", "reference": "REF1", "CheckoutRequestID": "ws_CO_1"}

    def fake(url, json, headers, timeout):
        seen.update(url=url, body=json, auth=headers["Authorization"])
        return R()

    monkeypatch.setattr(mpesa_mod.httpx, "post", fake)
    s = Settings(payhero_username="u", payhero_password="p", payhero_channel_id=133, public_base_url="https://f.test", supabase_service_role_key="k")
    assert s.payhero_enabled and s.stk_enabled
    out = mpesa_mod.payhero_stk_push(s, phone="254712345678", amount=1000, external_reference="dep1")
    assert out["CheckoutRequestID"] == "ws_CO_1" and out["reference"] == "REF1"
    assert seen["url"].endswith("/api/v2/payments") and seen["auth"].startswith("Basic ")
    assert seen["body"]["phone_number"] == "0712345678" and seen["body"]["channel_id"] == 133 and seen["body"]["provider"] == "m-pesa"
    assert seen["body"]["callback_url"].startswith("https://f.test/mpesa/payhero/")


def test_payhero_rejection_is_a_502(monkeypatch):
    class R:
        status_code = 400
        content = b"x"

        def json(self):
            return {"success": False, "error_message": "bad channel"}

    monkeypatch.setattr(mpesa_mod.httpx, "post", lambda *a, **k: R())
    s = Settings(payhero_username="u", payhero_password="p", payhero_channel_id=1, public_base_url="https://f.test", supabase_service_role_key="k")
    try:
        mpesa_mod.payhero_stk_push(s, phone="254712345678", amount=10, external_reference="d")
        raise AssertionError("should have raised")
    except HTTPException as e:
        assert e.status_code == 502 and "bad channel" in e.detail


def test_payhero_callback_rejects_wrong_secret():
    assert client.post("/mpesa/payhero/nope", json={}).status_code == 404


def _both_enabled():
    return Settings(
        mpesa_consumer_key="k", mpesa_consumer_secret="s", payhero_username="u", payhero_password="p", payhero_channel_id=1,
        public_base_url="https://f.test", supabase_service_role_key="srv",
    )


def _stk(monkeypatch, payhero, daraja):
    from app.auth import User, current_user
    from app.routers import mpesa as router

    inserted = {}
    monkeypatch.setattr(router, "get_settings", _both_enabled)
    monkeypatch.setattr(router.db, "select", lambda *a, **k: [{"partner": "deon"}])
    monkeypatch.setattr(router.db, "insert", lambda table, row, token=None, **k: inserted.update(row) or [row])
    monkeypatch.setattr(router.mpesa, "payhero_stk_push", payhero)
    monkeypatch.setattr(router.mpesa, "stk_push", daraja)
    app.dependency_overrides[current_user] = lambda: User(id="u1", email="a@b.co", name="A", token="t")
    try:
        r = client.post("/mpesa/stkpush", json={"partnership_id": "p", "phone": "0712345678", "amount_kes": 1000, "target_account_id": "fin:x", "partner": "deon"})
    finally:
        app.dependency_overrides.clear()
    return r, inserted


def _down(*a, **k):
    raise HTTPException(502, "down")


def test_payhero_is_tried_first(monkeypatch):
    r, row = _stk(monkeypatch, lambda s, **k: {"CheckoutRequestID": "ws_1", "reference": "R1"}, _down)
    assert r.status_code == 201, r.text
    assert row["provider"] == "payhero" and row["provider_reference"] == "R1"


def test_stk_falls_back_to_daraja_when_payhero_fails(monkeypatch):
    def payhero_down(s, **k):
        raise HTTPException(502, "PayHero rejected the request")

    r, row = _stk(monkeypatch, payhero_down, lambda *a, **k: {"CheckoutRequestID": "ws_2", "MerchantRequestID": "m1"})
    assert r.status_code == 201, r.text
    assert row["provider"] == "daraja" and row["checkout_request_id"] == "ws_2"


def test_stk_reports_the_last_error_when_both_fail(monkeypatch):
    r, _ = _stk(monkeypatch, _down, _down)
    assert r.status_code == 502


def test_newer_event_types_are_accepted():
    from app.schemas import EVENT_TYPES

    assert {"splits_set", "account_updated"} <= EVENT_TYPES
