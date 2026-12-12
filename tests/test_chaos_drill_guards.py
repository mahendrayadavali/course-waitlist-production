import argparse

from scripts.chaos_drill import build_report, check_guards, confirmation_token


def _args(**overrides):
    values = {"cluster": "c", "service": "course-waitlist-prod", "environment": "prod",
              "base_url": "https://x", "confirm": "CHAOS-prod", "rds_instance": "", "timeout": 60,
              "execute": False}
    values.update(overrides)
    return argparse.Namespace(**values)


def test_drill_refuses_without_allow_flag():
    problems = check_guards(_args(), {})
    assert any("ALLOW_CHAOS" in p for p in problems)


def test_drill_refuses_wrong_confirmation_or_environment_mismatch():
    assert check_guards(_args(confirm="yes"), {"ALLOW_CHAOS": "true"})
    assert check_guards(_args(environment="staging", confirm="CHAOS-staging"), {"ALLOW_CHAOS": "true"})


def test_drill_accepts_fully_confirmed_request():
    assert check_guards(_args(), {"ALLOW_CHAOS": "true"}) == []
    assert confirmation_token("prod") == "CHAOS-prod"


def test_report_requires_healthy_count_and_readiness():
    ok = build_report(100.0, 160.0, 2, 2, True, "stop-one-task")
    assert ok["recovered"] is True and ok["seconds_to_recover"] == 60.0
    not_ready = build_report(100.0, 160.0, 2, 2, False, "stop-one-task")
    assert not_ready["recovered"] is False
    never = build_report(100.0, None, 2, 1, False, "stop-one-task")
    assert never["recovered"] is False and never["seconds_to_recover"] is None
