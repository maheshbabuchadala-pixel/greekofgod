"""Business rules for accounts and sessions. Routes stay thin; this module holds the decisions."""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException

from app.core.config import settings
from app.core.security import (burn_verify, create_access_token, hash_password, needs_rehash,
                               verify_password)
from app.repositories import audit, tokens, users
from app.schemas.auth import RegisterRequest
from app.services import notify

COMMON_PASSWORDS = {
    "password123", "1234567890", "qwertyuiop", "password1234", "iloveyou123", "letmein1234",
    "welcome1234", "admin12345", "abcdefghij", "0123456789", "passw0rd123", "sarvasathi",
}
AUTO_VERIFIED_ROLES = {"learner", "graduate", "guardian"}  # educator / employer wait for manual review

GENERIC_REGISTER = "If this email can be registered, a verification link has been sent."
GENERIC_RESET = "If an account exists for this email, a reset link has been sent."


def check_password_policy(password: str, email: str) -> None:
    """Length-based policy (NIST style): 10+ chars, not a known weak password, not built from the email."""
    local = email.split("@")[0]
    if password.lower() in COMMON_PASSWORDS or (len(local) >= 4 and local in password.lower()):
        raise HTTPException(422, "That password is too easy to guess. Please choose a different one.")


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ---------------- registration & verification ----------------
def register(payload: RegisterRequest, ip: str) -> None:
    check_password_policy(payload.password, payload.email)
    pw_hash = hash_password(payload.password)  # hashed before the duplicate check: equal timing either way
    user = users.create(payload.email, pw_hash, payload.role, payload.role in AUTO_VERIFIED_ROLES,
                        payload.display_name, payload.locale)
    if user is None:
        audit.log_event(None, "register_duplicate", ip=ip)  # response stays identical (no account enumeration)
        return
    raw = tokens.create_auth_token(user["_id"], "verify_email", timedelta(hours=settings.verify_token_hours))
    notify.send_email(user["email"], "Verify your SARVASATHI AI account",
                      f"Welcome! Verify your email: {settings.frontend_url}/?verify={raw}\n"
                      f"The link expires in {settings.verify_token_hours} hours.")
    audit.log_event(user["_id"], "register", ip=ip)


def verify_email(raw_token: str, ip: str) -> None:
    rec = tokens.consume_auth_token(raw_token, "verify_email")
    if rec is None:
        raise HTTPException(400, "This link is invalid or has expired.")
    user = users.get_by_id(rec["user_id"])
    if user and user["status"] == "pending":
        users.set_fields(user["_id"], {"status": "active", "email_verified_at": datetime.now(timezone.utc)})
    audit.log_event(rec["user_id"], "verify_email", ip=ip)


# ---------------- sessions ----------------
def _issue(user: dict, family_id: Optional[str] = None) -> tuple[str, str]:
    refresh = tokens.create_refresh(user["_id"], family_id or uuid.uuid4().hex)
    return create_access_token(user["_id"], user["role"]), refresh


def login(email: str, password: str, ip: str) -> tuple[dict, str, str]:
    key = f"{email}|{ip}"
    if tokens.recent_failures(key, settings.lockout_minutes) >= settings.max_login_failures:
        audit.log_event(None, "login_locked", ip=ip)
        raise HTTPException(429, "Too many failed attempts. Please try again later.",
                            headers={"Retry-After": str(settings.lockout_minutes * 60)})

    bad = HTTPException(401, "Invalid email or password.")  # identical for unknown email and wrong password
    user = users.get_by_email(email)
    if user is None:
        burn_verify(password)
        tokens.record_failure(key)
        raise bad
    if not verify_password(user["password_hash"], password):
        tokens.record_failure(key)
        audit.log_event(None, "login_failed", target=user["_id"], ip=ip)
        raise bad

    if user["status"] == "pending":
        raise HTTPException(403, "Please verify your email before signing in.")
    if user["status"] != "active":
        raise HTTPException(403, "This account is not active.")

    tokens.clear_failures(key)
    fields = {"last_login_at": datetime.now(timezone.utc)}
    if needs_rehash(user["password_hash"]):
        fields["password_hash"] = hash_password(password)
    users.set_fields(user["_id"], fields)
    access, refresh = _issue(user)
    audit.log_event(user["_id"], "login", ip=ip)
    return user, access, refresh


def refresh_session(raw: str, ip: str) -> tuple[dict, str, str]:
    unauthorized = HTTPException(401, "Session expired. Please sign in again.")
    rec = tokens.get_refresh(raw)
    if rec is None:
        raise unauthorized
    if rec.get("revoked_at") is not None or not tokens.mark_refresh_used(rec["_id"]):
        # A rotated token was presented again: assume theft and end every session in this family.
        tokens.revoke_family(rec["family_id"])
        audit.log_event(rec["user_id"], "refresh_reuse_detected", ip=ip)
        raise unauthorized
    if _aware(rec["expires_at"]) <= datetime.now(timezone.utc):
        raise unauthorized
    user = users.get_by_id(rec["user_id"])
    if user is None or user["status"] != "active":
        tokens.revoke_family(rec["family_id"])
        raise unauthorized
    access, new_refresh = _issue(user, family_id=rec["family_id"])
    return user, access, new_refresh


def logout(raw: Optional[str], ip: str) -> None:
    if not raw:
        return
    rec = tokens.get_refresh(raw)
    if rec:
        tokens.revoke_family(rec["family_id"])
        audit.log_event(rec["user_id"], "logout", ip=ip)


# ---------------- password reset ----------------
def request_password_reset(email: str, ip: str) -> None:
    user = users.get_by_email(email)
    if user and user["status"] == "active":
        raw = tokens.create_auth_token(user["_id"], "password_reset", timedelta(minutes=settings.reset_token_minutes))
        notify.send_email(user["email"], "Reset your SARVASATHI AI password",
                          f"Reset your password: {settings.frontend_url}/?reset={raw}\n"
                          f"The link expires in {settings.reset_token_minutes} minutes. "
                          "If you did not ask for this, ignore this email.")
        audit.log_event(user["_id"], "password_reset_request", ip=ip)


def confirm_password_reset(raw: str, new_password: str, ip: str) -> None:
    rec = tokens.consume_auth_token(raw, "password_reset")
    if rec is None:
        raise HTTPException(400, "This link is invalid or has expired.")
    user = users.get_by_id(rec["user_id"])
    if user is None or user["status"] != "active":
        raise HTTPException(400, "This link is invalid or has expired.")
    check_password_policy(new_password, user["email"])
    users.set_fields(user["_id"], {"password_hash": hash_password(new_password)})
    tokens.revoke_all_for_user(user["_id"])  # sign out everywhere
    audit.log_event(user["_id"], "password_reset", ip=ip)


# ---------------- account deletion request ----------------
def request_deletion(user: dict, password: str, ip: str) -> None:
    """Marks the account for deletion and ends all sessions. Actual erasure is a separate retention job
    (not built yet), to be run after a grace period once the retention policy is approved."""
    if not verify_password(user["password_hash"], password):
        raise HTTPException(403, "Password is incorrect.")
    users.set_fields(user["_id"], {"status": "deletion_requested",
                                   "deletion_requested_at": datetime.now(timezone.utc)})
    tokens.revoke_all_for_user(user["_id"])
    audit.log_event(user["_id"], "deletion_requested", ip=ip)
