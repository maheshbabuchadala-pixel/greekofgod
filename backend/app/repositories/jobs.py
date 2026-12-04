import re
from typing import Optional

from app.data.seed import JOBS
from app.repositories.base import run

HIDE_ID = {"_id": 0}


def list_jobs(q: Optional[str] = None, work_mode: Optional[str] = None) -> list[dict]:
    def from_db(db):
        query: dict = {"status": "active"}  # expired / flagged listings are never shown
        if q:
            query["title"] = {"$regex": re.escape(q), "$options": "i"}  # escaped: no regex injection
        if work_mode:
            query["work_mode"] = work_mode
        return list(db.jobs.find(query, HIDE_ID).sort("last_checked", -1).limit(100))

    def from_seed():
        items = JOBS
        if q:
            items = [j for j in items if q.lower() in j["title"].lower()]
        if work_mode:
            items = [j for j in items if j["work_mode"] == work_mode]
        return list(items)

    return run(from_db, from_seed)


def get_job(job_id: str) -> Optional[dict]:
    return run(
        lambda db: db.jobs.find_one({"id": job_id, "status": "active"}, HIDE_ID),
        lambda: next((j for j in JOBS if j["id"] == job_id), None),
    )
