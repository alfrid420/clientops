"""Auth tests: login, bad password, expired/invalid tokens, rate limiting."""
from app.auth import create_access_token


def test_login_ok_returns_token_and_user(client, users):
    resp = client.post("/api/auth/login",
                       json={"email": "admin@clientops.demo", "password": "demo1234"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["email"] == "admin@clientops.demo"
    assert body["user"]["role"] == "admin"
    assert "password_hash" not in body["user"]


def test_login_wrong_password_401(client, users):
    resp = client.post("/api/auth/login",
                       json={"email": "admin@clientops.demo", "password": "wrong"})
    assert resp.status_code == 401


def test_login_unknown_email_401(client, users):
    resp = client.post("/api/auth/login",
                       json={"email": "nobody@example.com", "password": "demo1234"})
    assert resp.status_code == 401


def test_me_requires_auth(client):
    assert client.get("/api/auth/me").status_code == 401


def test_me_with_token(client, admin_headers):
    resp = client.get("/api/auth/me", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["email"] == "admin@clientops.demo"


def test_expired_token_rejected(client, users):
    token = create_access_token(users["admin"].id, "admin", expires_minutes=-1)
    resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_garbage_token_rejected(client):
    resp = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-token"})
    assert resp.status_code == 401


def test_login_rate_limit_after_5_failures(client, users):
    # Use a dedicated email so the lockout cannot leak into other tests
    # (the limiter is in-memory and shared across the suite).
    email = "lockout-probe@example.com"
    for _ in range(5):
        client.post("/api/auth/login", json={"email": email, "password": "wrong"})
    resp = client.post("/api/auth/login", json={"email": email, "password": "wrong"})
    assert resp.status_code == 429


def test_login_validation_rejects_bad_email(client):
    resp = client.post("/api/auth/login", json={"email": "not-an-email", "password": "x"})
    assert resp.status_code == 422
