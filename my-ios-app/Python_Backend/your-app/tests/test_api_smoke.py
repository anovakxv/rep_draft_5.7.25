"""Smoke tests for the core API paths every client (iOS, Android, web) depends on."""
import uuid

import pytest


def test_app_boots_and_pings(client):
    r = client.get("/ping")
    assert r.status_code == 200
    assert r.get_json() == {"message": "pong"}


def test_me_requires_auth(client):
    r = client.get("/api/user/me")
    assert r.status_code in (401, 403)


def test_security_headers(client):
    r = client.get("/ping")
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"


@pytest.mark.pg
def test_register_login_me(client):
    email = f"smoke-{uuid.uuid4().hex[:8]}@example.test"
    password = "Smoke-test-pass-123"

    r = client.post(
        "/api/user/register",
        data={"email": email, "password": password, "fname": "Smoke", "lname": "Test"},
    )
    assert r.status_code == 200, r.get_data(as_text=True)
    body = r.get_json()
    assert body.get("token"), body
    assert body["user"].get("id"), body

    r = client.post("/api/user/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.get_data(as_text=True)
    token = r.get_json()["token"]

    r = client.get("/api/user/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.get_data(as_text=True)
    assert email in r.get_data(as_text=True)  # self-view includes the member's own email


@pytest.mark.pg
def test_wrong_password_rejected(client):
    email = f"smoke-{uuid.uuid4().hex[:8]}@example.test"
    client.post("/api/user/register", data={"email": email, "password": "Right-pass-123"})
    r = client.post("/api/user/login", json={"email": email, "password": "wrong"})
    assert r.status_code in (400, 401, 403)


@pytest.mark.pg
def test_public_portals_list(client):
    r = client.get("/api/public/portals")
    assert r.status_code == 200
