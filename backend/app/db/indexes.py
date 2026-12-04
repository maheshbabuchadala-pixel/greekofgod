"""Indexes and collection validation (blueprint section 6 / Phase 2).

Validation is a second line of defence: the API still validates every input with Pydantic.
validationLevel "moderate" lets existing non-conforming docs be read while new writes are checked.
"""
import logging

from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import CollectionInvalid, PyMongoError

log = logging.getLogger("sarvasathi.db")

STR = {"bsonType": "string"}
STR_OR_NULL = {"bsonType": ["string", "null"]}
STR_LIST = {"bsonType": "array", "items": STR}

VALIDATORS = {
    "users": {
        "bsonType": "object",
        "required": ["status", "role", "created_at"],
        "properties": {
            "email": STR,
            "phone": STR,
            "password_hash": STR,
            "status": {"enum": ["pending", "active", "suspended", "deletion_requested", "deleted"]},
            "role": {"enum": ["guest", "child", "learner", "graduate", "guardian",
                              "educator", "employer", "admin"]},
            "locale": {"enum": ["en", "te", "hi"]},
        },
    },
    "courses": {
        "bsonType": "object",
        "required": ["id", "title", "zone", "language"],
        "properties": {"id": STR, "title": STR, "zone": STR, "language": STR,
                       "offline_allowed": {"bsonType": "bool"}},
    },
    "career_paths": {
        "bsonType": "object",
        "required": ["id", "role", "skills", "reviewed_at"],
        "properties": {"id": STR, "role": STR, "skills": STR_LIST, "qualifications": STR_LIST,
                       "reviewed_at": STR},
    },
    "jobs": {
        "bsonType": "object",
        "required": ["id", "title", "employer", "source", "source_url", "status", "last_checked"],
        "properties": {
            "id": STR, "title": STR, "employer": STR, "location": STR,
            "work_mode": {"enum": ["remote", "hybrid", "on-site"]},
            "type": {"enum": ["full-time", "part-time", "internship", "contract"]},
            "source": STR, "source_url": STR, "last_checked": STR,
            "deadline": STR_OR_NULL,
            "status": {"enum": ["active", "expired", "flagged", "closed"]},
            "is_demo": {"bsonType": "bool"},
        },
    },
}

# (collection, keys, options)
INDEXES = [
    # unique only when email/phone exist and are strings, so child/guardian-linked profiles can omit them
    ("users", [("email", ASCENDING)],
     {"unique": True, "partialFilterExpression": {"email": {"$type": "string"}}, "name": "uq_users_email"}),
    ("users", [("phone", ASCENDING)],
     {"unique": True, "partialFilterExpression": {"phone": {"$type": "string"}}, "name": "uq_users_phone"}),
    ("courses", [("id", ASCENDING)], {"unique": True, "name": "uq_courses_id"}),
    ("courses", [("zone", ASCENDING), ("language", ASCENDING)], {"name": "ix_courses_zone_lang"}),
    ("career_paths", [("id", ASCENDING)], {"unique": True, "name": "uq_career_paths_id"}),
    ("jobs", [("id", ASCENDING)], {"unique": True, "name": "uq_jobs_id"}),
    ("jobs", [("source", ASCENDING), ("source_url", ASCENDING)], {"unique": True, "name": "uq_jobs_source_url"}),
    ("jobs", [("status", ASCENDING), ("work_mode", ASCENDING), ("last_checked", DESCENDING)],
     {"name": "ix_jobs_status_mode_checked"}),
    ("saved_jobs", [("user_id", ASCENDING), ("job_id", ASCENDING)], {"unique": True, "name": "uq_saved_jobs"}),
    ("guardian_links", [("guardian_user_id", ASCENDING), ("dependent_profile_id", ASCENDING)],
     {"unique": True, "name": "uq_guardian_links"}),
    ("audit_logs", [("actor", ASCENDING), ("timestamp", DESCENDING)], {"name": "ix_audit_actor_time"}),
    # --- Phase 3 auth collections ---
    # TTL indexes below are PROPOSED retention rules for security data only (blueprint: TTL needs an approved
    # policy). Please confirm or change them: auth_tokens/refresh_tokens expire with the token;
    # login_attempts are kept 1 hour. Audit logs and user data have NO TTL.
    ("auth_tokens", [("token_hash", ASCENDING)], {"unique": True, "name": "uq_auth_tokens_hash"}),
    ("auth_tokens", [("user_id", ASCENDING), ("kind", ASCENDING)], {"name": "ix_auth_tokens_user_kind"}),
    ("auth_tokens", [("expires_at", ASCENDING)], {"expireAfterSeconds": 0, "name": "ttl_auth_tokens"}),
    ("refresh_tokens", [("token_hash", ASCENDING)], {"unique": True, "name": "uq_refresh_hash"}),
    ("refresh_tokens", [("family_id", ASCENDING)], {"name": "ix_refresh_family"}),
    ("refresh_tokens", [("user_id", ASCENDING)], {"name": "ix_refresh_user"}),
    ("refresh_tokens", [("expires_at", ASCENDING)], {"expireAfterSeconds": 0, "name": "ttl_refresh_tokens"}),
    ("login_attempts", [("key", ASCENDING), ("at", DESCENDING)], {"name": "ix_login_attempts_key"}),
    ("login_attempts", [("at", ASCENDING)], {"expireAfterSeconds": 3600, "name": "ttl_login_attempts"}),
]


def _apply_validator(db: Database, name: str, schema: dict) -> None:
    options = {"validator": {"$jsonSchema": schema}, "validationLevel": "moderate", "validationAction": "error"}
    try:
        db.create_collection(name, **options)
    except CollectionInvalid:  # already exists -> update validator in place
        db.command({"collMod": name, **options})


def ensure_schema(db: Database) -> bool:
    """Create collections, validators and indexes. Idempotent. Returns True on success."""
    try:
        for name, schema in VALIDATORS.items():
            _apply_validator(db, name, schema)
        for coll, keys, opts in INDEXES:
            db[coll].create_index(keys, **opts)
    except PyMongoError as exc:
        log.error("Schema/index setup failed (%s).", exc.__class__.__name__)
        return False
    log.info("MongoDB collections, validators and indexes are in place.")
    return True
