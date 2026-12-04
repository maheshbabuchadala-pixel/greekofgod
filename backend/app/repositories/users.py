import uuid
from datetime import datetime, timezone
from typing import Optional

from pymongo.errors import DuplicateKeyError

from app.repositories.base import require_db


def now() -> datetime:
    return datetime.now(timezone.utc)


def create(email: str, password_hash: str, role: str, role_verified: bool,
           display_name: str, locale: str) -> Optional[dict]:
    """Returns the new user, or None if the email already exists."""
    t = now()
    doc = {
        "_id": uuid.uuid4().hex,
        "email": email,
        "password_hash": password_hash,
        "role": role,
        "role_verified": role_verified,  # educators/employers stay False until reviewed
        "status": "pending",             # pending until the email is verified
        "display_name": display_name,
        "locale": locale,
        "adult_confirmed_at": t,
        "created_at": t,
        "updated_at": t,
    }
    try:
        require_db().users.insert_one(doc)
    except DuplicateKeyError:
        return None
    return doc


def get_by_email(email: str) -> Optional[dict]:
    return require_db().users.find_one({"email": email})


def get_by_id(user_id: str) -> Optional[dict]:
    return require_db().users.find_one({"_id": user_id})


def set_fields(user_id: str, fields: dict) -> None:
    require_db().users.update_one({"_id": user_id}, {"$set": {**fields, "updated_at": now()}})
