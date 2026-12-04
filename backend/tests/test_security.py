import time
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, require_roles
from app.core.config import settings
from app.core.ratelimit import RateLimiter
from app.core.security import (ALGORITHM, create_access_token, decode_access_token, hash_password,
                               hash_token, needs_rehash, verify_password)
from app.schemas.auth import RegisterRequest


# ---------- passwords ----------
def test_password_hash_roundtrip():
    h = hash_password("correct horse battery")
    assert h.startswith("$argon2id$")
    assert verify_password(h, "correct horse battery")
    assert not verify_password(h, "wrong password")
    assert not verify_password("not-a-hash", "anything")
    assert not needs_rehash(h)


# ---------- JWT ----------
def test_access_token_roundtrip():
    claims = decode_access_token(create_access_token("u1", "learner"))
    assert claims and claims["sub"] == "u1" and claims["typ"] == "access"


def test_tampered_and_foreign_tokens_rejected():
    good = create_access_token("u1", "learner")
    assert decode_access_token(good[:-3] + "abc") is None
    assert decode_access_token("garbage") is None
    # signed with another secret
    forged = jwt.encode({"sub": "u1", "typ": "access", "iss": settings.jwt_issuer,
                         "iat": datetime.now(timezone.utc), "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
                        "some-other-secret-value-0123456789", algorithm=ALGORITHM)
    assert decode_access_token(forged) is None
    # alg=none must never be accepted
    unsigned = jwt.encode({"sub": "u1", "typ": "access", "iss": settings.jwt_issuer,
                           "iat": datetime.now(timezone.utc), "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
                          None, algorithm="none")
    assert decode_access_token(unsigned) is None


def test_expired_and_wrong_type_rejected():
    now = datetime.now(timezone.utc)
    base = {"sub": "u1", "iss": settings.jwt_issuer, "iat": now}
    expired = jwt.encode({**base, "typ": "access", "exp": now - timedelta(seconds=5)}, settings.jwt_secret, algorithm=ALGORITHM)
    other = jwt.encode({**base, "typ": "refresh", "exp": now + timedelta(minutes=5)}, settings.jwt_secret, algorithm=ALGORITHM)
    assert decode_access_token(expired) is None
    assert decode_access_token(other) is None


def test_token_hash_is_stable_and_not_raw():
    assert hash_token("abc") == hash_token("abc") != "abc"


# ---------- request validation ----------
def _reg(**over):
    data = dict(email=" Test@Example.COM ", password="a-long-enough-pass", display_name="Ravi",
                role="learner", adult_confirmed=True)
    data.update(over)
    return data


def test_register_normalizes_email_and_blocks_privileged_roles():
    assert RegisterRequest(**_reg()).email == "test@example.com"
    for bad_role in ("admin", "child"):
        with pytest.raises(ValueError):
            RegisterRequest(**_reg(role=bad_role))
    with pytest.raises(ValueError):
        RegisterRequest(**_reg(adult_confirmed=False))
    with pytest.raises(ValueError):
        RegisterRequest(**_reg(is_admin=True))  # unknown fields are rejected
    with pytest.raises(ValueError):
        RegisterRequest(**_reg(password="short"))


# ---------- role guard (no database needed) ----------
def _guard_app(user):
    app = FastAPI()

    @app.get("/employer-only")
    def employer_only(u: dict = Depends(require_roles("employer"))):
        return {"ok": True}

    @app.get("/employer-any-verification")
    def employer_any(u: dict = Depends(require_roles("employer", verified=False))):
        return {"ok": True}

    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def test_require_roles():
    learner = {"_id": "1", "role": "learner", "role_verified": True}
    unverified_employer = {"_id": "2", "role": "employer", "role_verified": False}
    verified_employer = {"_id": "3", "role": "employer", "role_verified": True}
    assert _guard_app(learner).get("/employer-only").status_code == 403
    assert _guard_app(unverified_employer).get("/employer-only").status_code == 403
    assert _guard_app(unverified_employer).get("/employer-any-verification").status_code == 200
    assert _guard_app(verified_employer).get("/employer-only").status_code == 200


# ---------- rate limiter ----------
def test_rate_limiter_blocks_then_recovers(monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    rl = RateLimiter("t", limit=2, window_seconds=1)
    rl.check("ip"); rl.check("ip")
    with pytest.raises(HTTPException) as e:
        rl.check("ip")
    assert e.value.status_code == 429 and "Retry-After" in e.value.headers
    rl.check("other-ip")  # separate key unaffected
    time.sleep(1.1)
    rl.check("ip")  # window passed


def test_validate_for_env_rejects_weak_secret(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "jwt_secret", "change-me")
    with pytest.raises(RuntimeError):
        settings.validate_for_env()
