import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Path, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from pymongo.errors import PyMongoError

from app.api.v1 import auth as auth_routes
from app.api.v1 import saved_jobs as saved_jobs_routes
from app.api.v1 import users as users_routes
from app.core.config import settings
from app.db import client as mongo
from app.db.indexes import ensure_schema
from app.repositories import catalog
from app.repositories import jobs as jobs_repo
from app.repositories.base import DatabaseUnavailable

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("sarvasathi")

DB_STATE = "not_started"


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Graceful startup: the API still boots if MongoDB is down (readiness reports it)."""
    global DB_STATE
    settings.validate_for_env()  # refuses to boot outside local with a weak JWT secret
    DB_STATE = mongo.connect()
    if DB_STATE == "connected":
        ensure_schema(mongo.get_db())
    elif not settings.fallback_allowed:
        log.error("Database is %s and demo fallback is disabled; data endpoints will return 503.", DB_STATE)
    yield
    mongo.close()


app = FastAPI(title="SARVASATHI AI API", version="0.3.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,  # explicit allowlist; credentials need a non-wildcard origin
    allow_credentials=True,                   # lets the browser send the HttpOnly refresh cookie
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth_routes.router)
app.include_router(users_routes.router)
app.include_router(saved_jobs_routes.router)


@app.exception_handler(DatabaseUnavailable)
async def db_unavailable_handler(_: Request, __: DatabaseUnavailable):
    return JSONResponse(status_code=503, content={"detail": "Service temporarily unavailable. Please try again."})


@app.exception_handler(PyMongoError)
async def mongo_error_handler(_: Request, __: PyMongoError):
    return JSONResponse(status_code=503, content={"detail": "Service temporarily unavailable. Please try again."})


@app.get("/health")
def health():
    """Liveness: the process is up."""
    return {"status": "ok", "env": settings.app_env}


@app.get("/api/v1/status")
def status():
    """Readiness: reports database state; 503 when data cannot be served."""
    db_ok = mongo.ping()
    data_source = "mongodb" if db_ok else ("demo-fallback" if settings.fallback_allowed else "none")
    if db_ok:
        database = "connected"
    elif DB_STATE == "connected":
        database = "unavailable"  # was up at startup, lost since
    else:
        database = DB_STATE  # not_configured | unavailable | not_started
    body = {
        "status": "ok" if data_source != "none" else "degraded",
        "database": database,
        "data_source": data_source,
    }
    return JSONResponse(status_code=200 if data_source != "none" else 503, content=body)


@app.get("/api/v1/courses")
def list_courses(zone: Optional[str] = Query(None, max_length=50)):
    return {"items": catalog.list_courses(zone)}


@app.get("/api/v1/career/paths")
def career_paths():
    return {"items": catalog.list_career_paths()}


@app.get("/api/v1/jobs")
def list_jobs(
    q: Optional[str] = Query(None, max_length=100),
    work_mode: Optional[str] = Query(None, pattern="^(remote|hybrid|on-site)$"),
):
    return {"items": jobs_repo.list_jobs(q, work_mode),
            "note": "Demo data. Real listings must come from permitted sources."}


@app.get("/api/v1/jobs/{job_id}")
def get_job(job_id: str = Path(..., max_length=64)):
    job = jobs_repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


class StudyPlanRequest(BaseModel):
    goal: str = Field(min_length=3, max_length=200)
    hours_per_day: float = Field(gt=0, le=12)
    days: int = Field(default=7, ge=1, le=60)


@app.post("/api/v1/ai/study-plan")
def study_plan(req: StudyPlanRequest):
    """Rule-based demo. Swap for the AI gateway in Phase 6 (keys stay server-side)."""
    plan = []
    for d in range(1, req.days + 1):
        focus = "Learn new concept" if d % 3 else "Revise + practice quiz"
        plan.append({"day": d, "hours": req.hours_per_day, "focus": f"{focus}: {req.goal}"})
    return {"label": "Generated plan - please edit to suit you", "plan": plan}
