import pytest
from fastapi import HTTPException

from app import feature_flags
from app.main import _require_enrollment_writes


def test_parse_flags_ignores_unknown_and_invalid_values():
    assert feature_flags.parse_flags("enrollment_writes=off") == {"enrollment_writes": False}
    assert feature_flags.parse_flags("enrollment_writes=ON, unknown=off, enrollment_writes=maybe") == {
        "enrollment_writes": True}
    assert feature_flags.parse_flags(None) == {}


def test_default_is_enabled_when_unset(monkeypatch):
    monkeypatch.delenv("FEATURE_FLAGS", raising=False)
    assert feature_flags.is_enabled("enrollment_writes") is True


def test_kill_switch_blocks_enrollment_writes(monkeypatch):
    monkeypatch.setenv("FEATURE_FLAGS", "enrollment_writes=off")
    with pytest.raises(HTTPException) as exc:
        _require_enrollment_writes()
    assert exc.value.status_code == 503


def test_unknown_flag_name_is_an_error():
    with pytest.raises(KeyError):
        feature_flags.is_enabled("not_a_flag")


def test_kill_switch_over_http_returns_503(api_client, monkeypatch):
    api_client.post("/v1/offerings", json={"id": "FF-1", "capacity": 1})
    api_client.put("/v1/learners", json={"id": "ff-a", "completed_courses": []})
    monkeypatch.setenv("FEATURE_FLAGS", "enrollment_writes=off")
    response = api_client.post("/v1/offerings/FF-1/learners/ff-a/enroll")
    assert response.status_code == 503
    assert api_client.get("/v1/offerings/FF-1").status_code == 200  # reads stay available
