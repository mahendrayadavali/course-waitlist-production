from datetime import datetime, UTC

import pytest

from scripts.dora import summarise
from scripts.deployment_record import build_record

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)


def _rec(deployed, commit, outcome, restored=None):
    return build_record(commit_sha="abc", commit_time=commit, deployed_at=deployed, outcome=outcome,
                        restored_at=restored, run_id="1")


def test_summary_computes_all_four_dora_metrics():
    records = [
        _rec("2026-12-10T10:00:00+00:00", "2026-12-10T08:00:00+00:00", "success"),   # lead 2h
        _rec("2026-12-11T10:00:00+00:00", "2026-12-11T06:00:00+00:00", "success"),   # lead 4h
        _rec("2026-12-11T12:00:00+00:00", "2026-12-11T11:00:00+00:00", "rolled_back",
             "2026-12-11T12:30:00+00:00"),                                          # restore 30m
        _rec("2026-12-12T09:00:00+00:00", "2026-12-12T08:30:00+00:00", "success"),   # lead 0.5h
    ]
    summary = summarise(records, window_days=10, now=NOW)
    assert summary["deployments"] == 4
    assert summary["deployment_frequency_per_day"] == pytest.approx(0.4)
    assert summary["lead_time_hours_median"] == pytest.approx(2.0)
    assert summary["change_failure_rate_percent"] == pytest.approx(25.0)
    assert summary["time_to_restore_minutes_median"] == pytest.approx(30.0)
    assert summary["unrestored_failures"] == 0


def test_records_outside_the_window_are_excluded():
    old = _rec("2026-09-01T10:00:00+00:00", "2026-08-31T10:00:00+00:00", "success")
    summary = summarise([old], window_days=30, now=NOW)
    assert summary["deployments"] == 0 and summary["change_failure_rate_percent"] is None


def test_failed_deployment_without_restore_time_is_reported_not_hidden():
    summary = summarise([_rec("2026-12-12T09:00:00+00:00", "2026-12-12T08:00:00+00:00", "failed")],
                        window_days=7, now=NOW)
    assert summary["change_failure_rate_percent"] == 100.0
    assert summary["time_to_restore_minutes_median"] is None
    assert summary["unrestored_failures"] == 1


def test_record_validation():
    with pytest.raises(ValueError):
        build_record(commit_sha="a", commit_time="t", deployed_at="t", outcome="great",
                     restored_at=None, run_id="1")
    with pytest.raises(ValueError):
        build_record(commit_sha="a", commit_time="t", deployed_at="t", outcome="rolled_back",
                     restored_at=None, run_id="1")
