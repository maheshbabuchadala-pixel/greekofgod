import logging
from datetime import datetime, timezone
from typing import Optional

from pymongo.errors import PyMongoError

from app.core.security import hash_ip
from app.repositories.base import get_db

log = logging.getLogger("sarvasathi.audit")


def log_event(actor: Optional[str], action: str, target: Optional[str] = None, ip: Optional[str] = None) -> None:
    """Minimal metadata only: no emails, passwords, tokens or message content. Never breaks the request."""
    db = get_db()
    if db is None:
        return
    try:
        db.audit_logs.insert_one({
            "actor": actor, "action": action, "target": target,
            "timestamp": datetime.now(timezone.utc),
            "ip_hash": hash_ip(ip) if ip else None,
        })
    except PyMongoError:
        log.warning("Could not write audit event %s", action)
