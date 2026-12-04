from datetime import datetime, timezone

from app.repositories.base import require_db


def save(user_id: str, job_id: str) -> None:
    require_db().saved_jobs.update_one(
        {"user_id": user_id, "job_id": job_id},
        {"$setOnInsert": {"saved_at": datetime.now(timezone.utc)}}, upsert=True)


def unsave(user_id: str, job_id: str) -> None:
    require_db().saved_jobs.delete_one({"user_id": user_id, "job_id": job_id})


def list_jobs(user_id: str) -> list[dict]:
    """user_id always comes from the verified token, never from the request, so users only see their own rows."""
    db = require_db()
    ids = [d["job_id"] for d in db.saved_jobs.find({"user_id": user_id}).limit(500)]
    if not ids:
        return []
    return list(db.jobs.find({"id": {"$in": ids}, "status": "active"}, {"_id": 0}))
