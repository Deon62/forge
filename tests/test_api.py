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
