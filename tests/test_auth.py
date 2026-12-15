from fastapi.testclient import TestClient

from server import auth
from server.app import Dost, app


def test_welcome_login_preserves_dataset_login(monkeypatch):
    demo_user = {"id": auth.DEMO_USER, "email": "persona@example.com", "name": "Demo Persona"}
    monkeypatch.setattr(auth, "users", lambda: {demo_user["email"]: demo_user})
    monkeypatch.setattr(auth, "DEMO_PASSWORD", "existing-test-password")
    monkeypatch.setattr(Dost, "for_user", lambda user_id: None)
    client = TestClient(app)

    welcome = client.get("/api/demo-credentials").json()
    assert welcome == {"email": auth.WELCOME_EMAIL, "password": auth.WELCOME_PASSWORD}
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/login", json={**welcome, "password": "wrong"}).status_code == 401
    assert client.post("/api/login", json={**welcome, "email": demo_user["email"]}).status_code == 401

    login = client.post("/api/login", json=welcome)
    assert login.status_code == 200
    assert login.json() == {"user": demo_user}
    assert client.get("/api/me").json() == {"user": demo_user}

    client.post("/api/logout").raise_for_status()
    assert client.get("/api/me").status_code == 401
    existing_login = client.post("/api/login", json={"email": demo_user["email"], "password": auth.DEMO_PASSWORD})
    assert existing_login.status_code == 200
    assert existing_login.json() == {"user": demo_user}

    client.post("/api/logout").raise_for_status()
    previous_alias = client.post("/api/login", json={**welcome, "email": "demo@creditdost.example"})
    assert previous_alias.status_code == 200
    assert previous_alias.json() == {"user": demo_user}
