"""MongoDB connection management.

Rules from the blueprint: the connection string comes from the environment, startup
must fail gracefully, and clients never talk to MongoDB directly.
"""
import logging
from typing import Optional

from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.core.config import settings

log = logging.getLogger("sarvasathi.db")

_client: Optional[MongoClient] = None


def connect() -> str:
    """Try to connect and ping. Returns 'connected', 'not_configured' or 'unavailable'.

    Never raises and never logs the URI or driver error text (may contain credentials/hosts).
    """
    global _client
    if not settings.mongodb_uri:
        log.warning("MONGODB_URI is not set; running without a database.")
        return "not_configured"
    try:
        client = MongoClient(
            settings.mongodb_uri,
            serverSelectionTimeoutMS=settings.mongodb_timeout_ms,
            connectTimeoutMS=settings.mongodb_timeout_ms,
            retryWrites=True,
            tz_aware=True,  # datetimes come back timezone-aware (UTC)
            appname="sarvasathi-ai",
        )
        client.admin.command("ping")
    except PyMongoError as exc:
        log.error("MongoDB connection failed (%s).", exc.__class__.__name__)
        return "unavailable"
    _client = client
    log.info("MongoDB connected (database=%s).", settings.mongodb_db)
    return "connected"


def get_db() -> Optional[Database]:
    return _client[settings.mongodb_db] if _client is not None else None


def ping() -> bool:
    if _client is None:
        return False
    try:
        _client.admin.command("ping")
        return True
    except PyMongoError:
        return False


def close() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None
