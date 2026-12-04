"""Load demo data into MongoDB (idempotent).

Run from the backend folder:   python -m app.db.seed_db
Refuses to run when APP_ENV=production: demo jobs must never appear in production.
"""
import sys
from datetime import datetime, timezone

from app.core.config import settings
from app.data.seed import CAREER_PATHS, COURSES, JOBS
from app.db import client
from app.db.indexes import ensure_schema


def _upsert_all(coll, docs, extra=None):
    now = datetime.now(timezone.utc)
    for d in docs:
        doc = {**d, **(extra or {}), "updated_at": now}
        coll.update_one({"id": d["id"]}, {"$set": doc, "$setOnInsert": {"created_at": now}}, upsert=True)


def main() -> int:
    if settings.app_env == "production":
        print("Refusing to seed demo data in production.")
        return 1
    state = client.connect()
    if state != "connected":
        print(f"Cannot seed: database is {state}. Check MONGODB_URI and Atlas network access.")
        return 1
    db = client.get_db()
    if not ensure_schema(db):
        print("Schema setup failed; see log output.")
        return 1
    _upsert_all(db.courses, COURSES)
    _upsert_all(db.career_paths, CAREER_PATHS)
    _upsert_all(db.jobs, JOBS, extra={"status": "active", "is_demo": True})
    print(f"Seeded: {len(COURSES)} courses, {len(CAREER_PATHS)} career paths, {len(JOBS)} demo jobs.")
    client.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
