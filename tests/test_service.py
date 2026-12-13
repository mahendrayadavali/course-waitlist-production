"""Business-rule tests independent of AWS and PostgreSQL infrastructure."""
import pytest
from fastapi import HTTPException

from app import service
from app.schemas import LearnerUpsert, OfferingCreate
from app.models import Registration


def seed_offering(db, capacity=1, prerequisites=None):
    service.create_offering(
        db,
        OfferingCreate(id="TEST-COURSE", capacity=capacity, prerequisites=prerequisites or []),
    )


def test_create_duplicate_offering_conflict(db_session):
    seed_offering(db_session)
    with pytest.raises(HTTPException) as exc:
        seed_offering(db_session)
    assert exc.value.status_code == 409


def test_enrollment_requires_existing_offering_and_learner(db_session):
    with pytest.raises(HTTPException) as missing_offering:
        service.enroll(db_session, "MISSING", "student")
    assert missing_offering.value.status_code == 404

    seed_offering(db_session)
    with pytest.raises(HTTPException) as missing_learner:
        service.enroll(db_session, "TEST-COURSE", "missing-student")
    assert missing_learner.value.status_code == 404


def test_ineligible_learner_is_not_registered(db_session):
    seed_offering(db_session, prerequisites=["CS101"])
    service.upsert_learner(db_session, LearnerUpsert(id="student", completed_courses=[]))
    result = service.enroll(db_session, "TEST-COURSE", "student")
    assert result["status"] == "NOT_ELIGIBLE"
    assert service.snapshot(db_session, "TEST-COURSE")["enrolled"] == []


def test_capacity_and_waitlist_position_are_enforced(db_session):
    seed_offering(db_session, capacity=1)
    for learner in ("a", "b", "c"):
        service.upsert_learner(db_session, LearnerUpsert(id=learner))
    assert service.enroll(db_session, "TEST-COURSE", "a")["status"] == "ENROLLED"
    assert service.enroll(db_session, "TEST-COURSE", "b")["position"] == 1
    assert service.enroll(db_session, "TEST-COURSE", "c")["position"] == 2
    snapshot = service.snapshot(db_session, "TEST-COURSE")
    assert len(snapshot["enrolled"]) == 1
    assert snapshot["waitlist"] == ["b", "c"]


def test_duplicate_enrollment_is_idempotent(db_session):
    seed_offering(db_session)
    service.upsert_learner(db_session, LearnerUpsert(id="a"))
    service.enroll(db_session, "TEST-COURSE", "a")
    duplicate = service.enroll(db_session, "TEST-COURSE", "a")
    assert duplicate["status"] == "ALREADY_ENROLLED"
    assert db_session.query(Registration).count() == 1


def test_dropping_waitlisted_learner_does_not_promote(db_session):
    seed_offering(db_session)
    for learner in ("a", "b"):
        service.upsert_learner(db_session, LearnerUpsert(id=learner))
        service.enroll(db_session, "TEST-COURSE", learner)
    result = service.drop(db_session, "TEST-COURSE", "b")
    assert result["status"] == "REMOVED_FROM_WAITLIST"
    assert result["promoted"] == []


def test_drop_unknown_registration_is_idempotent(db_session):
    seed_offering(db_session)
    result = service.drop(db_session, "TEST-COURSE", "unknown")
    assert result == {"learner_id": "unknown", "status": "NOT_REGISTERED", "promoted": []}


def test_transcript_update_without_waitlist_promotes_nothing(db_session):
    seed_offering(db_session, prerequisites=["MATH101"])
    service.upsert_learner(db_session, LearnerUpsert(id="student-a", completed_courses=["MATH101"]))
    service.upsert_learner(db_session, LearnerUpsert(id="student-b", completed_courses=[]))
    service.enroll(db_session, "TEST-COURSE", "student-a")
    # student-b is ineligible, so is not queued; a transcript update stores the change and promotes no one.
    result = service.upsert_learner(
        db_session, LearnerUpsert(id="student-b", completed_courses=["MATH101"])
    )
    assert result == {"learner_id": "student-b", "promoted": []}
    assert service.snapshot(db_session, "TEST-COURSE")["waitlist"] == []


def test_learner_snapshot_reports_own_status_and_position(db_session):
    seed_offering(db_session, capacity=1)
    for learner in ("a", "b", "c"):
        service.upsert_learner(db_session, LearnerUpsert(id=learner))
        service.enroll(db_session, "TEST-COURSE", learner)
    view = service.learner_snapshot(db_session, "TEST-COURSE", "c")
    assert view == {
        "offering_id": "TEST-COURSE", "capacity": 1, "seats_available": 0,
        "waitlist_count": 2, "your_status": "WAITLISTED", "your_position": 2,
    }
    stranger = service.learner_snapshot(db_session, "TEST-COURSE", "nobody")
    assert stranger["your_status"] == "NOT_REGISTERED"
    assert stranger["your_position"] is None


def test_learner_snapshot_missing_offering_returns_404(db_session):
    with pytest.raises(HTTPException) as exc:
        service.learner_snapshot(db_session, "MISSING", "a")
    assert exc.value.status_code == 404


def test_snapshot_missing_offering_returns_404(db_session):
    with pytest.raises(HTTPException) as exc:
        service.snapshot(db_session, "MISSING")
    assert exc.value.status_code == 404


def test_ineligible_waiter_is_retained_and_rechecked_when_transcript_changes(db_session):
    seed_offering(db_session, prerequisites=["MATH101"])
    service.upsert_learner(db_session, LearnerUpsert(id="seat-holder", completed_courses=["MATH101"]))
    service.upsert_learner(db_session, LearnerUpsert(id="queued", completed_courses=["MATH101"]))
    service.enroll(db_session, "TEST-COURSE", "seat-holder")
    service.enroll(db_session, "TEST-COURSE", "queued")

    # Losing a prerequisite must not delete a waitlist registration.
    service.upsert_learner(db_session, LearnerUpsert(id="queued", completed_courses=[]))
    released = service.drop(db_session, "TEST-COURSE", "seat-holder")
    assert released["promoted"] == []
    assert service.snapshot(db_session, "TEST-COURSE")["waitlist"] == ["queued"]

    # A later transcript update makes the retained waiter eligible again.
    update = service.upsert_learner(
        db_session, LearnerUpsert(id="queued", completed_courses=["MATH101"])
    )
    assert update["promoted"] == ["queued"]
    assert service.snapshot(db_session, "TEST-COURSE")["enrolled"] == ["queued"]


def test_duplicate_waitlist_enrollment_preserves_original_position(db_session):
    seed_offering(db_session)
    for learner in ("seat", "waiting-one", "waiting-two"):
        service.upsert_learner(db_session, LearnerUpsert(id=learner))
    service.enroll(db_session, "TEST-COURSE", "seat")
    service.enroll(db_session, "TEST-COURSE", "waiting-one")
    service.enroll(db_session, "TEST-COURSE", "waiting-two")

    duplicate = service.enroll(db_session, "TEST-COURSE", "waiting-two")
    assert duplicate["status"] == "ALREADY_WAITLISTED"
    assert duplicate["position"] == 2
    assert service.snapshot(db_session, "TEST-COURSE")["waitlist"] == ["waiting-one", "waiting-two"]


def test_schema_normalizes_course_codes_and_deduplicates():
    payload = OfferingCreate(
        id="CS-NORM", capacity=1, prerequisites=[" cs101 ", "CS101", "math101"]
    )
    assert payload.prerequisites == ["CS101", "MATH101"]
    learner = LearnerUpsert(id="  student  ", completed_courses=[" cs101 ", "CS101"])
    assert learner.id == "student"
    assert learner.completed_courses == ["CS101"]


def test_schema_rejects_blank_prerequisite():
    with pytest.raises(ValueError):
        OfferingCreate(id="CS-BAD", capacity=1, prerequisites=["   "])


def test_queue_order_uses_registration_id_not_task_clock(db_session):
    """Clock drift between ECS tasks must not let a later arrival jump the queue."""
    from datetime import UTC, datetime, timedelta

    seed_offering(db_session, capacity=1)
    for learner in ("a", "b", "c"):
        service.upsert_learner(db_session, LearnerUpsert(id=learner))
    service.enroll(db_session, "TEST-COURSE", "a")
    service.enroll(db_session, "TEST-COURSE", "b")
    service.enroll(db_session, "TEST-COURSE", "c")
    # Simulate "c" being written by a task whose clock runs an hour behind.
    late = db_session.query(Registration).filter_by(learner_id="c").one()
    late.created_at = datetime.now(UTC) - timedelta(hours=1)
    db_session.commit()

    assert service.snapshot(db_session, "TEST-COURSE")["waitlist"] == ["b", "c"]
    assert service.enroll(db_session, "TEST-COURSE", "c")["position"] == 2
    assert service.drop(db_session, "TEST-COURSE", "a")["promoted"] == ["b"]
