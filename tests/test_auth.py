import asyncio
import base64
import hashlib
import hmac
import time

from fastapi.testclient import TestClient

from server import auth
from server.app import PERSONAS, Dost, app
from server.loader import load


def test_guest_opens_original_test_persona_and_can_switch(monkeypatch):
    def unexpected_documents(*args):
        raise AssertionError("The demo must use the original static ledger")

    default_id, next_id = PERSONAS[0][0], PERSONAS[1][0]
    monkeypatch.setattr("server.app.DEMO_USER", default_id)
    monkeypatch.setattr(auth, "DEMO_PASSWORD", "")
    monkeypatch.setattr("server.documents.list_docs", unexpected_documents)
    monkeypatch.setattr(Dost, "_cache", {(default_id, False): object()})
    client = TestClient(app, base_url="https://testserver")

    assert client.get("/api/me").status_code == 401
    assert client.get("/api/demo-credentials").status_code == 404
    login = client.post("/api/guest")
    assert login.json() == {"user": {"id": default_id, "name": auth.user_by_id(default_id)["name"], "guest": True}}
    assert "HttpOnly" in login.headers["set-cookie"] and "Secure" in login.headers["set-cookie"]
    assert client.get("/api/me").json() == login.json()

    dashboard = client.get("/api/dashboard").json()
    source_id = dashboard["balances"][0]["source_ids"][0]
    baseline = load(default_id)
    assert dashboard["balances"][0]["amount"] == next(iter(baseline.balances.values())).amount
    assert client.get(f"/api/sources?ids={source_id}").json()["sources"][0]["text"] == baseline.sources[source_id].text[:900]
    assert client.get("/api/graph").status_code == 200
    assert client.post("/api/check-deadlines?simulate_balance=100").json()["fire"] is True

    demo_users = client.get("/api/demo-users").json()["users"]
    assert next_id in {user["id"] for user in demo_users}
    assert all("email" not in user for user in demo_users)
    assert client.post("/api/switch-user", json={"user_id": "unlisted"}).status_code == 400
    switched = client.post("/api/switch-user", json={"user_id": next_id})
    assert switched.json()["user"]["id"] == next_id
    assert client.get("/api/me").json() == switched.json()
    assert client.get("/api/dashboard").status_code == 200
    assert client.get("/api/documents").json() == {"documents": []}
    assert client.post("/api/documents", files={"file": ("test.txt", b"sample")}).status_code == 403
    assert asyncio.run(Dost.for_user(next_id, demo=True).set_reminder({"confirmed": True}))["status"] == "not_set"
    assert client.get("/api/reminders").json() == {"reminders": []}

    client.post("/api/logout").raise_for_status()
    assert client.get("/api/me").status_code == 401


def test_account_login_still_works_and_old_demo_access_expires(monkeypatch):
    user = {"id": PERSONAS[0][0], "email": "persona@example.com", "name": "Demo Persona"}
    monkeypatch.setattr(auth, "users", lambda: {user["email"]: user})
    monkeypatch.setattr(auth, "DEMO_PASSWORD", "configured-test-password")
    monkeypatch.setattr(Dost, "for_user", lambda user_id: None)
    client = TestClient(app)

    for alias in ("demo@fintrace.example", "demo@creditdost.example"):
        assert client.post("/api/login", json={"email": alias, "password": "demo123"}).status_code == 401

    old_payload = f"{user['id']}|{int(time.time()) + 60}"
    old_mac = hmac.new(auth._SECRET, old_payload.encode(), hashlib.sha256).hexdigest()
    old_cookie = base64.urlsafe_b64encode(f"{old_payload}|{old_mac}".encode()).decode()
    assert auth.verify(old_cookie) is None

    credentials = {"email": user["email"], "password": auth.DEMO_PASSWORD}
    response = client.post("/api/login", json=credentials)
    assert response.json() == {"user": user}
    assert client.get("/api/me").json() == {"user": user}

    monkeypatch.setattr(auth, "DEMO_PASSWORD", "")
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/login", json=credentials).status_code == 401
