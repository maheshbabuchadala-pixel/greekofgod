"""One-time tokens (email verify / password reset), refresh tokens and login-attempt counters.

Only SHA-256 hashes of tokens are stored. Expired rows are removed by TTL indexes (see db/indexes.py).
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from app.core.config import settings
from app.core.security import hash_token, new_token
from app.repositories.base import require_db


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---- one-time tokens ----
def create_auth_token(user_id: str, kind: str, ttl: timedelta) -> str:
    db = require_db()
    db.auth_tokens.delete_many({"user_id": user_id, "kind": kind})  # only the newest link works
    raw = new_token()
    t = _now()
    db.auth_tokens.insert_one({"token_hash": hash_token(raw), "user_id": user_id, "kind": kind,
                               "created_at": t, "expires_at": t + ttl})
    return raw


def consume_auth_token(raw: str, kind: str) -> Optional[dict]:
    """Atomically validate and delete; a token can be used exactly once."""
    return require_db().auth_tokens.find_one_and_delete(
        {"token_hash": hash_token(raw), "kind": kind, "expires_at": {"$gt": _now()}})


# ---- refresh tokens (rotating, grouped in families) ----
def create_refresh(user_id: str, family_id: str) -> str:
    raw = new_token()
    t = _now()
    require_db().refresh_tokens.insert_one({
        "token_hash": hash_token(raw), "user_id": user_id, "family_id": family_id,
        "created_at": t, "expires_at": t + timedelta(days=settings.refresh_token_days), "revoked_at": None})
    return raw


def get_refresh(raw: str) -> Optional[dict]:
    return require_db().refresh_tokens.find_one({"token_hash": hash_token(raw)})


def mark_refresh_used(token_id) -> bool:
    """True only for the first caller; a second use of the same token returns False (reuse)."""
    res = require_db().refresh_tokens.update_one({"_id": token_id, "revoked_at": None},
                                                 {"$set": {"revoked_at": _now()}})
    return res.modified_count == 1


def revoke_family(family_id: str) -> None:
    require_db().refresh_tokens.update_many({"family_id": family_id, "revoked_at": None},
                                            {"$set": {"revoked_at": _now()}})


def revoke_all_for_user(user_id: str) -> None:
    require_db().refresh_tokens.update_many({"user_id": user_id, "revoked_at": None},
                                            {"$set": {"revoked_at": _now()}})


# ---- login attempt counters (brute-force protection) ----
def record_failure(key: str) -> None:
    require_db().login_attempts.insert_one({"key": key, "at": _now()})


def recent_failures(key: str, window_minutes: int) -> int:
    since = _now() - timedelta(minutes=window_minutes)
    return require_db().login_attempts.count_documents({"key": key, "at": {"$gte": since}})


def clear_failures(key: str) -> None:
    require_db().login_attempts.delete_many({"key": key})
