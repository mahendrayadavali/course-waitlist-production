"""Fault-injection tests: the API must fail safely, return clean errors and never leave partial writes.

These run in CI on every change. The live counterpart is scripts/chaos_drill.py.
"""
from sqlalchemy.exc import OperationalError

from app import service
from app.db import get_db
from app.main import app
from app.models import Registration
from app.schemas import LearnerUpsert, OfferingCreate


def _outage_error():
    return OperationalError("SELECT 1", {}, Exception("connection refused"))


class _DownDatabase:
    """Stands in for a session whose every statement fails, as during an RDS outage."""

    def execute(self, *args, **kwargs):
        raise _outage_error()

    def close(self):
        pass


def test_readiness_reports_503_when_database_is_down(api_client):
    app.dependency_overrides[get_db] = lambda: _DownDatabase()
    response = api_client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"detail": "Database temporarily unavailable"}
    # Liveness must not depend on the database: a DB outage should not restart healthy tasks.
    assert api_client.get("/health/live").status_code == 200


def test_commit_failure_mid_enrollment_leaves_no_partial_write(api_client, db_session, monkeypatch):
    service.create_offering(db_session, OfferingCreate(id="CHAOS-1", capacity=1))
    service.upsert_learner(db_session, LearnerUpsert(id="chaos-a"))

    def failing_commit():
        raise _outage_error()

    monkeypatch.setattr(db_session, "commit", failing_commit)
    response = api_client.post("/v1/offerings/CHAOS-1/learners/chaos-a/enroll")
    assert response.status_code == 503

    db_session.rollback()
    assert db_session.query(Registration).count() == 0


def test_client_retry_after_transient_failure_enrolls_exactly_once(api_client, db_session, monkeypatch):
    service.create_offering(db_session, OfferingCreate(id="CHAOS-2", capacity=1))
    service.upsert_learner(db_session, LearnerUpsert(id="chaos-b"))

    real_commit = db_session.commit
    failures_left = {"count": 1}

    def flaky_commit():
        if failures_left["count"] > 0:
            failures_left["count"] -= 1
            raise _outage_error()
        return real_commit()

    monkeypatch.setattr(db_session, "commit", flaky_commit)
    first = api_client.post("/v1/offerings/CHAOS-2/learners/chaos-b/enroll")
    assert first.status_code == 503

    db_session.rollback()
    retry = api_client.post("/v1/offerings/CHAOS-2/learners/chaos-b/enroll")
    assert retry.status_code == 200
    assert retry.json()["status"] == "ENROLLED"
    again = api_client.post("/v1/offerings/CHAOS-2/learners/chaos-b/enroll")
    assert again.json()["status"] == "ALREADY_ENROLLED"
    assert db_session.query(Registration).count() == 1
