from sqlalchemy import select, func
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models import Offering, Learner, Registration

def _courses(raw: list[str]) -> set[str]:
    return set(raw)

def _promote(db: Session, offering: Offering) -> list[str]:
    """Fill free seats from the queue, preserving FIFO among eligible learners.

    Queue order is the registration id. Every registration for an offering is inserted while the
    offering row is locked, so ids follow lock order. Wall-clock timestamps from different ECS tasks
    can drift, so they are kept for auditing only and never decide queue position.
    """
    enrolled_count = db.scalar(select(func.count()).select_from(Registration).where(
        Registration.offering_id == offering.id, Registration.status == "ENROLLED"))
    free = offering.capacity - (enrolled_count or 0)
    if free <= 0:
        return []
    prereqs = _courses(offering.prerequisites)
    # Lock queued registration rows so competing promotions cannot claim the same seat.
    rows = db.execute(select(Registration, Learner).join(
        Learner, Learner.id == Registration.learner_id
    ).where(Registration.offering_id == offering.id, Registration.status == "WAITLISTED")
      .order_by(Registration.id).with_for_update(of=Registration)).all()
    promoted = []
    for reg, learner in rows:
        if free <= 0:
            break
        if prereqs.issubset(_courses(learner.completed_courses)):
            reg.status = "ENROLLED"
            promoted.append(learner.id)
            free -= 1
    return promoted

def create_offering(db: Session, payload):
    if db.get(Offering, payload.id):
        raise HTTPException(409, "Offering already exists")
    offering = Offering(id=payload.id, capacity=payload.capacity,
                        prerequisites=sorted(set(payload.prerequisites)))
    db.add(offering)
    db.commit()
    return offering

def upsert_learner(db: Session, payload):
    learner = db.get(Learner, payload.id)
    courses = sorted(set(c.strip() for c in payload.completed_courses))
    if any(not c for c in courses):
        raise HTTPException(422, "Course codes must be non-empty")
    if learner is None:
        learner = Learner(id=payload.id, completed_courses=courses)
        db.add(learner)
    else:
        learner.completed_courses = courses
    db.flush()
    promoted = []
    # A transcript change can only affect offerings where this learner is waiting, so lock just those
    # (in id order to avoid deadlocks) instead of every offering, which serialised all enrollments.
    waiting_on = select(Registration.offering_id).where(
        Registration.learner_id == learner.id, Registration.status == "WAITLISTED")
    offerings = db.scalars(select(Offering).where(Offering.id.in_(waiting_on))
                           .order_by(Offering.id).with_for_update()).all()
    for offering in offerings:
        promoted.extend(_promote(db, offering))
    db.commit()
    return {"learner_id": learner.id, "promoted": promoted}

def enroll(db: Session, offering_id: str, learner_id: str):
    # Serialize enrollment/drop operations for one offering around its capacity count.
    offering = db.scalar(select(Offering).where(Offering.id == offering_id).with_for_update())
    if not offering:
        raise HTTPException(404, "Offering not found")
    learner = db.get(Learner, learner_id)
    if not learner:
        raise HTTPException(404, "Learner not found")
    existing = db.scalar(select(Registration).where(
        Registration.offering_id == offering_id, Registration.learner_id == learner_id))
    if existing:
        position = None
        if existing.status == "WAITLISTED":
            position = db.scalar(select(func.count()).select_from(Registration).where(
                Registration.offering_id == offering_id, Registration.status == "WAITLISTED",
                Registration.id <= existing.id))
        db.commit()
        return {"learner_id": learner_id, "status": "ALREADY_" + existing.status,
                "position": position, "promoted": []}
    # Existing eligible waiters get first claim before a newcomer, preventing queue bypass.
    promoted = _promote(db, offering)
    if not set(offering.prerequisites).issubset(_courses(learner.completed_courses)):
        db.commit()
        return {"learner_id": learner_id, "status": "NOT_ELIGIBLE", "promoted": promoted}
    count = db.scalar(select(func.count()).select_from(Registration).where(
        Registration.offering_id == offering_id, Registration.status == "ENROLLED"))
    status = "ENROLLED" if (count or 0) < offering.capacity else "WAITLISTED"
    reg = Registration(offering_id=offering_id, learner_id=learner_id, status=status)
    db.add(reg)
    db.flush()
    position = None
    if status == "WAITLISTED":
        position = db.scalar(select(func.count()).select_from(Registration).where(
            Registration.offering_id == offering_id, Registration.status == "WAITLISTED"))
    db.commit()
    return {"learner_id": learner_id, "status": status, "position": position, "promoted": promoted}

def drop(db: Session, offering_id: str, learner_id: str):
    offering = db.scalar(select(Offering).where(Offering.id == offering_id).with_for_update())
    if not offering:
        raise HTTPException(404, "Offering not found")
    reg = db.scalar(select(Registration).where(
        Registration.offering_id == offering_id, Registration.learner_id == learner_id).with_for_update())
    if not reg:
        db.commit()
        return {"learner_id": learner_id, "status": "NOT_REGISTERED", "promoted": []}
    if reg.status == "WAITLISTED":
        db.delete(reg)
        db.commit()
        return {"learner_id": learner_id, "status": "REMOVED_FROM_WAITLIST", "promoted": []}
    db.delete(reg)
    db.flush()
    promoted = _promote(db, offering)
    db.commit()
    return {"learner_id": learner_id, "status": "DROPPED", "promoted": promoted}

def learner_snapshot(db: Session, offering_id: str, learner_id: str | None):
    """Non-admin view: seat counts and the caller's own status only (no other learner IDs)."""
    offering = db.get(Offering, offering_id)
    if not offering:
        raise HTTPException(404, "Offering not found")
    rows = db.execute(select(Registration.learner_id, Registration.status).where(
        Registration.offering_id == offering_id).order_by(Registration.id)).all()
    enrolled_count = sum(1 for r in rows if r.status == "ENROLLED")
    waiting = [r.learner_id for r in rows if r.status == "WAITLISTED"]
    mine = next((r for r in rows if learner_id is not None and r.learner_id == learner_id), None)
    position = None
    if mine is not None and mine.status == "WAITLISTED":
        position = waiting.index(mine.learner_id) + 1
    return {"offering_id": offering_id, "capacity": offering.capacity,
            "seats_available": offering.capacity - enrolled_count,
            "waitlist_count": len(waiting),
            "your_status": mine.status if mine is not None else "NOT_REGISTERED",
            "your_position": position}

def snapshot(db: Session, offering_id: str):
    offering = db.get(Offering, offering_id)
    if not offering:
        raise HTTPException(404, "Offering not found")
    rows = db.execute(select(Registration.learner_id, Registration.status).where(
        Registration.offering_id == offering_id).order_by(Registration.id)).all()
    enrolled = [r.learner_id for r in rows if r.status == "ENROLLED"]
    waiting = [r.learner_id for r in rows if r.status == "WAITLISTED"]
    return {"offering_id": offering_id, "capacity": offering.capacity,
            "seats_available": offering.capacity-len(enrolled),
            "enrolled": enrolled, "waitlist": waiting}
