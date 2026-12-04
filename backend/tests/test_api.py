from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


def client():
    return TestClient(app)


def test_health_is_liveness_only():
    with client() as c:
        r = c.get("/health")
        assert r.status_code == 200 and r.json()["status"] == "ok"


def test_status_reports_fallback_when_db_not_configured():
    with client() as c:
        r = c.get("/api/v1/status")
        assert r.status_code == 200
        body = r.json()
        assert body["database"] == "not_configured"
        assert body["data_source"] == "demo-fallback"


def test_jobs_filter_and_not_found():
    with client() as c:
        remote = c.get("/api/v1/jobs", params={"work_mode": "remote"}).json()["items"]
        assert remote and all(j["work_mode"] == "remote" for j in remote)
        assert c.get("/api/v1/jobs/does-not-exist").status_code == 404
        assert c.get("/api/v1/jobs", params={"work_mode": "bogus"}).status_code == 422


def test_fallback_disabled_returns_503(monkeypatch):
    monkeypatch.setattr(settings, "use_seed_fallback", False)
    with client() as c:
        assert c.get("/api/v1/jobs").status_code == 503
        assert c.get("/api/v1/status").status_code == 503


def test_study_plan_validation():
    with client() as c:
        ok = c.post("/api/v1/ai/study-plan", json={"goal": "Learn SQL", "hours_per_day": 2, "days": 3})
        assert ok.status_code == 200 and len(ok.json()["plan"]) == 3
        bad = c.post("/api/v1/ai/study-plan", json={"goal": "x", "hours_per_day": 99})
        assert bad.status_code == 422
