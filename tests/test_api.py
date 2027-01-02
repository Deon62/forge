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
