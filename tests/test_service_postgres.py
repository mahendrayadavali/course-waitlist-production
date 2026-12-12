"""Real PostgreSQL integration tests for row locks and concurrent seat allocation.

Run only against a dedicated disposable test database using TEST_POSTGRES_URL.
SQLite is intentionally not used here because it does not implement PostgreSQL
row-level SELECT FOR UPDATE semantics.
"""
import os
import threading
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import Learner, Offering, Registration
from app.schemas import LearnerUpsert, OfferingCreate
from app import service

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="Set TEST_POSTGRES_URL to run PostgreSQL locking/concurrency integration tests",
)


def _session_factory():
    """Create independent DB connections for worker threads, never SQLite sessions."""
    engine = create_engine(POSTGRES_URL, pool_size=20, max_overflow=5, pool_pre_ping=True)
    return engine, sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _cleanup(factory, engine, offering_id, learner_ids):
    """Remove only records created by this test, even when an assertion fails."""
    with factory() as db:
        db.query(Registration).filter(Registration.offering_id == offering_id).delete()
        db.query(Learner).filter(Learner.id.in_(learner_ids)).delete(synchronize_session=False)
        db.query(Offering).filter(Offering.id == offering_id).delete()
        db.commit()
    engine.dispose()


def test_fifo_promotion_and_concurrent_capacity():
    engine, factory = _session_factory()
    suffix = uuid.uuid4().hex[:10]
    offering_id = f"it-{suffix}"
    learner_ids = [f"learner-{suffix}-{i}" for i in range(18)]
    try:
        # CI runs Alembic first; create_all also makes this test usable on a clean disposable DB.
        Base.metadata.create_all(engine)
        with factory() as db:
            service.create_offering(
                db, OfferingCreate(id=offering_id, capacity=3, prerequisites=["CS101"])
            )
            for learner_id in learner_ids:
                service.upsert_learner(
                    db, LearnerUpsert(id=learner_id, completed_courses=["CS101"])
                )

        barrier = threading.Barrier(len(learner_ids))
        errors = []
        error_lock = threading.Lock()

        def worker(learner_id):
            try:
                barrier.wait(timeout=15)
                with factory() as db:
                    service.enroll(db, offering_id, learner_id)
            except Exception as exc:  # collect thread failures for assertion in main thread
                with error_lock:
                    errors.append(exc)

        threads = [threading.Thread(target=worker, args=(learner_id,)) for learner_id in learner_ids]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        assert not any(thread.is_alive() for thread in threads), "worker deadlock/timeout"
        assert not errors, repr(errors)
        with factory() as db:
            state = service.snapshot(db, offering_id)
            assert len(state["enrolled"]) == 3, "capacity must never be exceeded"
            assert len(state["waitlist"]) == 15
            dropped = state["enrolled"][0]
            result = service.drop(db, offering_id, dropped)
            assert result["status"] == "DROPPED"
            assert len(result["promoted"]) == 1
            after = service.snapshot(db, offering_id)
            assert len(after["enrolled"]) == 3
            assert after["enrolled"][-1] == state["waitlist"][0], "promotion must be FIFO"
    finally:
        _cleanup(factory, engine, offering_id, learner_ids)


def test_skip_and_retain_ineligible_waiter():
    engine, factory = _session_factory()
    suffix = uuid.uuid4().hex[:10]
    offering_id = f"skip-{suffix}"
    learner_ids = [f"skip-learner-{suffix}-{n}" for n in "abc"]
    a, b, c = learner_ids
    try:
        Base.metadata.create_all(engine)
        with factory() as db:
            service.create_offering(
                db, OfferingCreate(id=offering_id, capacity=1, prerequisites=["MATH101"])
            )
            for learner_id in learner_ids:
                service.upsert_learner(
                    db, LearnerUpsert(id=learner_id, completed_courses=["MATH101"])
                )
            service.enroll(db, offering_id, a)
            service.enroll(db, offering_id, b)
            service.enroll(db, offering_id, c)
            service.upsert_learner(db, LearnerUpsert(id=b, completed_courses=[]))
            dropped = service.drop(db, offering_id, a)
            assert dropped["promoted"] == [c], "skip ineligible waiter but preserve their queue entry"
            assert service.snapshot(db, offering_id)["waitlist"] == [b]
            service.upsert_learner(
                db, LearnerUpsert(id=b, completed_courses=["MATH101"])
            )
            promoted = service.drop(db, offering_id, c)
            assert promoted["promoted"] == [b], "retained waiter becomes eligible and is promoted"
            assert service.snapshot(db, offering_id)["enrolled"] == [b]
    finally:
        _cleanup(factory, engine, offering_id, learner_ids)
