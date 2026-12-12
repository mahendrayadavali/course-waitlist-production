"""Correctness invariants for enrollment data, checked by a scheduled job and by tests.

Each violation is a dict with a `check` name so that alarms and dashboards can group them.
The transactional service code should make every check pass; these checks catch bugs, manual
database edits and migration mistakes that the application code cannot prevent.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Learner, Offering, Registration


def find_violations(db: Session) -> list[dict]:
    violations: list[dict] = []
    offerings = db.scalars(select(Offering).order_by(Offering.id)).all()

    enrolled_counts = dict(db.execute(
        select(Registration.offering_id, func.count())
        .where(Registration.status == "ENROLLED")
        .group_by(Registration.offering_id)
    ).all())

    for offering in offerings:
        enrolled = enrolled_counts.get(offering.id, 0)
        if enrolled > offering.capacity:
            violations.append({
                "check": "over_capacity",
                "offering_id": offering.id,
                "enrolled": enrolled,
                "capacity": offering.capacity,
            })

    duplicates = db.execute(
        select(Registration.offering_id, Registration.learner_id)
        .group_by(Registration.offering_id, Registration.learner_id)
        .having(func.count() > 1)
    ).all()
    for offering_id, _learner_id in duplicates:
        violations.append({"check": "duplicate_registration", "offering_id": offering_id})

    for offering in offerings:
        if offering.capacity - enrolled_counts.get(offering.id, 0) <= 0:
            continue
        waiters = db.execute(
            select(Learner.completed_courses)
            .join(Registration, Registration.learner_id == Learner.id)
            .where(Registration.offering_id == offering.id, Registration.status == "WAITLISTED")
        ).all()
        prerequisites = set(offering.prerequisites)
        for (completed,) in waiters:
            if prerequisites.issubset(set(completed)):
                violations.append({"check": "eligible_waiter_with_free_seat", "offering_id": offering.id})
                break

    return violations
