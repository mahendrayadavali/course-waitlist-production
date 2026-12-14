"""Property-based tests: random operation sequences checked against a simple reference model.

Hypothesis generates sequences of enroll, drop and transcript updates. After every step the
database-backed service must match an obviously-correct in-memory model, and the core invariants
(capacity, no duplicates, no idle seat while an eligible learner waits) must hold.
"""
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import service
from app.db import Base
from app.schemas import LearnerUpsert, OfferingCreate

LEARNERS = ["l0", "l1", "l2", "l3"]
PREREQ = "CS101"

# Weighted towards enrollments and mostly-eligible learners so queues actually form; a uniform mix
# spends most examples on empty waitlists and rarely exercises promotion order.
learner = st.sampled_from(LEARNERS)
mostly_true = st.sampled_from([True, True, True, False])
operations = st.lists(
    st.one_of(
        st.tuples(st.just("enroll"), learner),
        st.tuples(st.just("enroll"), learner),
        st.tuples(st.just("enroll"), learner),
        st.tuples(st.just("drop"), learner),
        st.tuples(st.just("transcript"), learner, st.booleans()),
    ),
    max_size=30,
)


class Model:
    """Reference behaviour, written for clarity rather than speed."""

    def __init__(self, capacity: int, eligible: dict[str, bool]):
        self.capacity = capacity
        self.eligible = dict(eligible)
        self.enrolled: set[str] = set()
        self.waitlist: list[str] = []

    def promote(self) -> list[str]:
        promoted = []
        for learner in list(self.waitlist):
            if len(self.enrolled) >= self.capacity:
                break
            if self.eligible[learner]:
                self.waitlist.remove(learner)
                self.enrolled.add(learner)
                promoted.append(learner)
        return promoted

    def enroll(self, learner: str) -> str:
        if learner in self.enrolled:
            return "ALREADY_ENROLLED"
        if learner in self.waitlist:
            return "ALREADY_WAITLISTED"
        self.promote()
        if not self.eligible[learner]:
            return "NOT_ELIGIBLE"
        if len(self.enrolled) < self.capacity:
            self.enrolled.add(learner)
            return "ENROLLED"
        self.waitlist.append(learner)
        return "WAITLISTED"

    def drop(self, learner: str) -> str:
        if learner in self.enrolled:
            self.enrolled.remove(learner)
            self.promote()
            return "DROPPED"
        if learner in self.waitlist:
            self.waitlist.remove(learner)
            return "REMOVED_FROM_WAITLIST"
        return "NOT_REGISTERED"

    def transcript(self, learner: str, eligible: bool) -> None:
        self.eligible[learner] = eligible
        if learner in self.waitlist:
            self.promote()


def _fresh_session():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False},
                           poolclass=StaticPool, future=True)
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()


# Known-tricky cases always run in addition to the random ones.
@example(capacity=1, initially_eligible=[True] * 4,  # FIFO: the earliest waiter is promoted
         ops=[("enroll", "l0"), ("enroll", "l1"), ("enroll", "l2"), ("drop", "l0")])
@example(capacity=1, initially_eligible=[True] * 4,  # skip-and-retain: ineligible waiter keeps its place
         ops=[("enroll", "l0"), ("enroll", "l1"), ("enroll", "l2"), ("transcript", "l1", False),
              ("drop", "l0"), ("transcript", "l1", True), ("drop", "l2")])
@settings(max_examples=400, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(capacity=st.integers(min_value=1, max_value=2),
       initially_eligible=st.lists(mostly_true, min_size=len(LEARNERS), max_size=len(LEARNERS)),
       ops=operations)
def test_service_matches_reference_model(capacity, initially_eligible, ops):
    engine, db = _fresh_session()
    try:
        eligible = dict(zip(LEARNERS, initially_eligible, strict=True))
        model = Model(capacity, eligible)
        service.create_offering(db, OfferingCreate(id="PROP", capacity=capacity, prerequisites=[PREREQ]))
        for learner, ok in eligible.items():
            service.upsert_learner(db, LearnerUpsert(id=learner, completed_courses=[PREREQ] if ok else []))

        for op in ops:
            if op[0] == "enroll":
                assert service.enroll(db, "PROP", op[1])["status"] == model.enroll(op[1])
            elif op[0] == "drop":
                assert service.drop(db, "PROP", op[1])["status"] == model.drop(op[1])
            else:
                _, learner, ok = op
                service.upsert_learner(db, LearnerUpsert(id=learner, completed_courses=[PREREQ] if ok else []))
                model.transcript(learner, ok)

            snap = service.snapshot(db, "PROP")
            assert set(snap["enrolled"]) == model.enrolled
            assert snap["waitlist"] == model.waitlist  # exact FIFO order
            # Invariants that must hold whatever the model says.
            assert len(snap["enrolled"]) <= capacity
            assert len(set(snap["enrolled"] + snap["waitlist"])) == len(snap["enrolled"]) + len(snap["waitlist"])
            if len(snap["enrolled"]) < capacity:
                assert not any(model.eligible[w] for w in snap["waitlist"]), "seat idle while an eligible learner waits"
    finally:
        db.close()
        engine.dispose()
