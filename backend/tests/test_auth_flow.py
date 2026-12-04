"""End-to-end auth tests against a REAL MongoDB.

Skipped unless MONGODB_TEST_URI is set. Use a throw-away Atlas cluster or local mongod; each run
creates and then drops its own uniquely named database.

    set MONGODB_TEST_URI=mongodb+srv://...      (PowerShell: $env:MONGODB_TEST_URI="...")
    python -m pytest tests/test_auth_flow.py -v
"""
import os
import re
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db import client as mongo
from app.main import app
from app.services import notify

pytestmark = pytest.mark.skipif(not os.getenv("MONGODB_TEST_URI"), reason="MONGODB_TEST_URI not set")

PW = "a-strong-test-password"
COOKIE_PATH = "/api/v1/auth"


@pytest.fixture()
def env(monkeypatch):
    outbox = []
    monkeypatch.setattr(notify, "send_email", lambda to, subject, body: outbox.append((to, subject, body)))
    db_name = f"sarvasathi_test_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(settings, "mongodb_uri", os.environ["MONGODB_TEST_URI"])
    monkeypatch.setattr(settings, "mongodb_db", db_name)
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    with TestClient(app) as c:
        db = mongo.get_db()
        db.jobs.insert_one({"id": "jt1", "title": "Test Job", "employer": "X", "source": "t",
                            "source_url": "https://example.com/1", "status": "active", "last_checked": "2026-12-02"})
        yield c, outbox
        db.client.drop_database(db_name)


def _email():
    return f"user_{uuid.uuid4().hex[:8]}@example.com"


def _token_from(outbox, key):
    return re.search(rf"[?&]{key}=([\w-]+)", outbox[-1][2]).group(1)


def _signup(c, outbox, email=None, role="learner", verify=True):
    email = email or _email()
    r = c.post("/api/v1/auth/register", json={"email": email, "password": PW, "display_name": "Tester",
                                              "role": role, "adult_confirmed": True})
    assert r.status_code == 202
    if verify:
        assert c.post("/api/v1/auth/verify-email", json={"token": _token_from(outbox, "verify")}).status_code == 200
    return email


def _login(c, email, password=PW):
    return c.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_register_verify_login_me(env):
    c, outbox = env
    email = _signup(c, outbox, verify=False)
    assert _login(c, email).status_code == 403  # not verified yet
    assert c.post("/api/v1/auth/verify-email", json={"token": _token_from(outbox, "verify")}).status_code == 200
    r = _login(c, email)
    assert r.status_code == 200
    me = c.get("/api/v1/users/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.status_code == 200 and me.json()["email"] == email
    assert "password" not in me.text
    assert c.get("/api/v1/users/me").status_code == 401


def test_verify_link_is_single_use(env):
    c, outbox = env
    _signup(c, outbox)
    token = _token_from(outbox, "verify")
    assert c.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 400


def test_no_account_enumeration(env):
    c, outbox = env
    email = _signup(c, outbox)
    again = c.post("/api/v1/auth/register", json={"email": email, "password": PW, "display_name": "T",
                                                  "role": "learner", "adult_confirmed": True})
    fresh = c.post("/api/v1/auth/register", json={"email": _email(), "password": PW, "display_name": "T",
                                                  "role": "learner", "adult_confirmed": True})
    assert again.status_code == fresh.status_code == 202 and again.json() == fresh.json()
    wrong_pw = _login(c, email, "wrong-password-123")
    unknown = _login(c, _email())
    assert wrong_pw.status_code == unknown.status_code == 401 and wrong_pw.json() == unknown.json()


def test_lockout_after_repeated_failures(env):
    c, outbox = env
    email = _signup(c, outbox)
    for _ in range(settings.max_login_failures):
        assert _login(c, email, "wrong-password-123").status_code == 401
    assert _login(c, email).status_code == 429  # even the right password is blocked while locked


def test_refresh_rotation_and_reuse_detection(env):
    c, outbox = env
    email = _signup(c, outbox)
    assert _login(c, email).status_code == 200
    old = c.cookies.get("refresh_token", path=COOKIE_PATH)
    assert old
    r = c.post("/api/v1/auth/refresh")
    assert r.status_code == 200
    new = c.cookies.get("refresh_token", path=COOKIE_PATH)
    assert new and new != old
    # replaying the old (already rotated) token is treated as theft
    c.cookies.clear()
    assert c.post("/api/v1/auth/refresh", headers={"Cookie": f"refresh_token={old}"}).status_code == 401
    # ...and kills the whole family, including the newest token
    c.cookies.clear()
    assert c.post("/api/v1/auth/refresh", headers={"Cookie": f"refresh_token={new}"}).status_code == 401


def test_logout_ends_session(env):
    c, outbox = env
    email = _signup(c, outbox)
    _login(c, email)
    raw = c.cookies.get("refresh_token", path=COOKIE_PATH)
    assert c.post("/api/v1/auth/logout").status_code == 204
    c.cookies.clear()
    assert c.post("/api/v1/auth/refresh", headers={"Cookie": f"refresh_token={raw}"}).status_code == 401


def test_cookie_endpoints_reject_foreign_origin(env):
    c, outbox = env
    email = _signup(c, outbox)
    r = c.post("/api/v1/auth/login", json={"email": email, "password": PW}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_privilege_escalation_blocked(env):
    c, outbox = env
    bad = c.post("/api/v1/auth/register", json={"email": _email(), "password": PW, "display_name": "T",
                                                "role": "admin", "adult_confirmed": True})
    assert bad.status_code == 422
    email = _signup(c, outbox)
    token = _login(c, email).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    assert c.patch("/api/v1/users/me", json={"role": "admin"}, headers=h).status_code == 422
    assert c.patch("/api/v1/users/me", json={"status": "active", "role_verified": True}, headers=h).status_code == 422
    assert c.patch("/api/v1/users/me", json={"display_name": "New Name"}, headers=h).json()["display_name"] == "New Name"


def test_employer_starts_unverified(env):
    c, outbox = env
    email = _signup(c, outbox, role="employer")
    me = c.get("/api/v1/users/me", headers={"Authorization": f"Bearer {_login(c, email).json()['access_token']}"}).json()
    assert me["role"] == "employer" and me["role_verified"] is False


def test_saved_jobs_are_private_per_user(env):
    c, outbox = env
    a = {"Authorization": f"Bearer {_login(c, _signup(c, outbox)).json()['access_token']}"}
    b = {"Authorization": f"Bearer {_login(c, _signup(c, outbox)).json()['access_token']}"}
    assert c.post("/api/v1/jobs/jt1/save", headers=a).status_code == 204
    assert [j["id"] for j in c.get("/api/v1/saved-jobs", headers=a).json()["items"]] == ["jt1"]
    assert c.get("/api/v1/saved-jobs", headers=b).json()["items"] == []  # B cannot see A's data
    assert c.delete("/api/v1/jobs/jt1/save", headers=b).status_code == 204  # B's delete only touches B's rows
    assert len(c.get("/api/v1/saved-jobs", headers=a).json()["items"]) == 1
    assert c.post("/api/v1/jobs/nope/save", headers=a).status_code == 404
    assert c.get("/api/v1/saved-jobs").status_code == 401


def test_password_reset_revokes_sessions(env):
    c, outbox = env
    email = _signup(c, outbox)
    _login(c, email)
    raw = c.cookies.get("refresh_token", path=COOKIE_PATH)
    assert c.post("/api/v1/auth/password-reset/request", json={"email": email}).status_code == 202
    reset = _token_from(outbox, "reset")
    new_pw = "another-strong-password"
    assert c.post("/api/v1/auth/password-reset/confirm", json={"token": reset, "new_password": new_pw}).status_code == 200
    assert c.post("/api/v1/auth/password-reset/confirm", json={"token": reset, "new_password": new_pw}).status_code == 400
    c.cookies.clear()
    assert c.post("/api/v1/auth/refresh", headers={"Cookie": f"refresh_token={raw}"}).status_code == 401
    assert _login(c, email, PW).status_code == 401
    assert _login(c, email, new_pw).status_code == 200
    # unknown email gets the same answer (no enumeration)
    assert c.post("/api/v1/auth/password-reset/request", json={"email": _email()}).status_code == 202


def test_account_deletion_request(env):
    c, outbox = env
    email = _signup(c, outbox)
    h = {"Authorization": f"Bearer {_login(c, email).json()['access_token']}"}
    assert c.request("DELETE", "/api/v1/users/me", json={"password": "wrong-password-123"}, headers=h).status_code == 403
    assert c.request("DELETE", "/api/v1/users/me", json={"password": PW}, headers=h).status_code == 204
    assert c.get("/api/v1/users/me", headers=h).status_code == 401  # access ends immediately
    assert _login(c, email).status_code == 403
