from typing import Callable, TypeVar

from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.core.config import settings
from app.db.client import get_db

T = TypeVar("T")


class DatabaseUnavailable(Exception):
    """Raised when MongoDB is needed but cannot be used and fallback is not allowed."""


def require_db() -> Database:
    """For data that must never be faked (accounts, tokens, consents): no demo fallback."""
    db = get_db()
    if db is None:
        raise DatabaseUnavailable()
    return db


def run(db_fn: Callable[[Database], T], fallback_fn: Callable[[], T]) -> T:
    """Run a DB operation; on outage use demo data only where settings allow it."""
    db = get_db()
    if db is not None:
        try:
            return db_fn(db)
        except PyMongoError:
            pass  # fall through to fallback / 503
    if settings.fallback_allowed:
        return fallback_fn()
    raise DatabaseUnavailable()
