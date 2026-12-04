"""Reference example of object-level authorization: every query is scoped to the token's user id."""
from fastapi import APIRouter, Depends, HTTPException, Path, Response

from app.api.deps import get_current_user
from app.repositories import jobs as jobs_repo
from app.repositories import saved_jobs

router = APIRouter(prefix="/api/v1", tags=["saved-jobs"])


@router.get("/saved-jobs")
def my_saved_jobs(user: dict = Depends(get_current_user)):
    return {"items": saved_jobs.list_jobs(user["_id"])}


@router.post("/jobs/{job_id}/save", status_code=204)
def save_job(job_id: str = Path(..., max_length=64), user: dict = Depends(get_current_user)):
    if jobs_repo.get_job(job_id) is None:
        raise HTTPException(404, "Job not found")
    saved_jobs.save(user["_id"], job_id)
    return Response(status_code=204)


@router.delete("/jobs/{job_id}/save", status_code=204)
def unsave_job(job_id: str = Path(..., max_length=64), user: dict = Depends(get_current_user)):
    saved_jobs.unsave(user["_id"], job_id)
    return Response(status_code=204)
