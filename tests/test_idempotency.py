"""Idempotency-Key behaviour for enroll and drop retries."""
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException

from app import service
from app.models import IdempotencyRecord
from app.schemas import LearnerUpsert, OfferingCreate

KEY = ("user-a", "retry-key-0001")


def _seed(db, capacity=1):
    service.create_offering(db, OfferingCreate(id="IDEM", capacity=capacity))
    for learner in ("a", "b"):
        service.upsert_learner(db, LearnerUpsert(id=learner))


def test_retried_enroll_replays_the_original_outcome(db_session):
    _seed(db_session)
    first = service.enroll(db_session, "IDEM", "a", KEY)
    retry = service.enroll(db_session, "IDEM", "a", KEY)
    assert first["status"] == "ENROLLED"
    assert retry["status"] == "ENROLLED"  # not ALREADY_ENROLLED: the client sees what it asked for
    assert retry["idempotent_replay"] is True


def test_retried_drop_does_not_drop_a_later_re_enrollment(db_session):
    """The case state-idempotency alone misses: drop, re-enroll, then a delayed retry of the drop."""
    _seed(db_session)
    service.enroll(db_session, "IDEM", "a")
    drop_key = ("a", "drop-attempt-01")
    assert service.drop(db_session, "IDEM", "a", drop_key)["status"] == "DROPPED"
    assert service.enroll(db_session, "IDEM", "a")["status"] == "ENROLLED"
    retry = service.drop(db_session, "IDEM", "a", drop_key)
    assert retry["idempotent_replay"] is True
    assert service.snapshot(db_session, "IDEM")["enrolled"] == ["a"]


def test_key_reused_for_a_different_request_is_rejected(db_session):
    _seed(db_session, capacity=2)
    service.enroll(db_session, "IDEM", "a", KEY)
    with pytest.raises(HTTPException) as exc:
        service.drop(db_session, "IDEM", "a", KEY)
    assert exc.value.status_code == 422


def test_keys_are_scoped_per_caller(db_session):
    _seed(db_session, capacity=2)
    service.enroll(db_session, "IDEM", "a", ("user-a", "shared-key-01"))
    other = service.enroll(db_session, "IDEM", "b", ("user-b", "shared-key-01"))
    assert other["status"] == "ENROLLED"
    assert "idempotent_replay" not in other


def test_expired_key_is_treated_as_new(db_session):
    _seed(db_session)
    service.enroll(db_session, "IDEM", "a", KEY)
    record = db_session.get(IdempotencyRecord, KEY)
    record.created_at = datetime.now(UTC) - timedelta(hours=25)
    db_session.commit()
    again = service.enroll(db_session, "IDEM", "a", KEY)
    assert again["status"] == "ALREADY_ENROLLED"
    assert "idempotent_replay" not in again


def test_api_accepts_header_and_validates_format(api_client):
    api_client.post("/v1/offerings", json={"id": "IDEM-API", "capacity": 1})
    api_client.put("/v1/learners", json={"id": "learner-x"})
    url = "/v1/offerings/IDEM-API/learners/learner-x/enroll"
    headers = {"Idempotency-Key": "0b6f8c0e-5d1a-4c47-9a39-2d9b1c1f7e11"}
    first = api_client.post(url, headers=headers)
    retry = api_client.post(url, headers=headers)
    assert first.json()["status"] == "ENROLLED"
    assert retry.json()["status"] == "ENROLLED"
    assert retry.json()["idempotent_replay"] is True
    assert api_client.post(url, headers={"Idempotency-Key": "bad key!"}).status_code == 422
