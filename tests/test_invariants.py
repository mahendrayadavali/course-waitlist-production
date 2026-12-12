"""Invariant checks detect corrupted state that the transactional service would never produce."""
from app import service
from app.invariants import find_violations
from app.models import Registration
from app.schemas import LearnerUpsert, OfferingCreate


def _offering(db, capacity, prerequisites=None):
    service.create_offering(db, OfferingCreate(id="INV-1", capacity=capacity,
                                               prerequisites=prerequisites or []))


def test_healthy_state_has_no_violations(db_session):
    _offering(db_session, capacity=1)
    for learner in ("a", "b"):
        service.upsert_learner(db_session, LearnerUpsert(id=learner))
        service.enroll(db_session, "INV-1", learner)
    assert find_violations(db_session) == []


def test_detects_over_capacity(db_session):
    _offering(db_session, capacity=1)
    for learner in ("a", "b"):
        service.upsert_learner(db_session, LearnerUpsert(id=learner))
        db_session.add(Registration(offering_id="INV-1", learner_id=learner, status="ENROLLED"))
    db_session.commit()
    checks = [v["check"] for v in find_violations(db_session)]
    assert "over_capacity" in checks


def test_detects_eligible_waiter_with_free_seat(db_session):
    _offering(db_session, capacity=2, prerequisites=["CS101"])
    service.upsert_learner(db_session, LearnerUpsert(id="waiter", completed_courses=["CS101"]))
    db_session.add(Registration(offering_id="INV-1", learner_id="waiter", status="WAITLISTED"))
    db_session.commit()
    checks = [v["check"] for v in find_violations(db_session)]
    assert checks == ["eligible_waiter_with_free_seat"]
