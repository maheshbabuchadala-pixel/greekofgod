import re
from typing import Optional

from app.data.seed import CAREER_PATHS, COURSES
from app.repositories.base import run

HIDE_ID = {"_id": 0}


def list_courses(zone: Optional[str] = None) -> list[dict]:
    def from_db(db):
        query = {"zone": {"$regex": f"^{re.escape(zone)}$", "$options": "i"}} if zone else {}
        return list(db.courses.find(query, HIDE_ID).limit(200))

    def from_seed():
        return [c for c in COURSES if not zone or c["zone"].lower() == zone.lower()]

    return run(from_db, from_seed)


def list_career_paths() -> list[dict]:
    return run(lambda db: list(db.career_paths.find({}, HIDE_ID).limit(200)), lambda: list(CAREER_PATHS))
