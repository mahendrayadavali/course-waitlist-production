from datetime import datetime, UTC

import pytest

from scripts.error_budget import budget_status, collect, publish


def test_consumption_is_relative_to_allowed_failures():
    # 50,000 requests at 99.9% allow 50 failures, so 25 failures is 50% consumed.
    status = budget_status(total_requests=50_000, bad_requests=25)
    assert status["budget_consumed_percent"] == pytest.approx(50.0)


def test_policy_bands_follow_slo_md_thresholds():
    # 100,000 requests at 99.9% allow 100 failures.
    assert budget_status(100_000, 49)["policy_band"] == "normal"
    assert budget_status(100_000, 50)["policy_band"] == "review"
    assert budget_status(100_000, 75)["policy_band"] == "sre-review"
    assert budget_status(100_000, 100)["policy_band"] == "freeze"


def test_no_traffic_and_no_failures_is_zero_consumed():
    status = budget_status(0, 0)
    assert status["budget_consumed_percent"] == 0.0
    assert status["budget_remaining_percent"] == 100.0


def test_failures_without_allowance_exhaust_the_budget():
    status = budget_status(0, 3)
    assert status["budget_consumed_percent"] is None
    assert status["policy_band"] == "freeze"
    assert status["budget_remaining_percent"] == 0.0


def test_invalid_target_is_rejected():
    with pytest.raises(ValueError):
        budget_status(10, 0, slo_target=1.0)


class FakeCloudWatch:
    def __init__(self, requests, errors):
        self.values = {"RequestCount": requests, "HTTPCode_Target_5XX_Count": errors}
        self.puts = []

    def get_metric_statistics(self, **kwargs):
        value = self.values[kwargs["MetricName"]]
        return {"Datapoints": [{"Sum": float(value)}]}

    def put_metric_data(self, **kwargs):
        self.puts.append(kwargs)


def test_collect_reads_alb_metrics_over_window():
    cw = FakeCloudWatch(requests=200_000, errors=100)
    now = datetime(2026, 12, 12, tzinfo=UTC)
    status = collect("app/lb/abc", 30, now=now, cloudwatch=cw)
    assert status["total_requests"] == 200_000
    assert status["bad_requests"] == 100
    assert status["budget_consumed_percent"] == pytest.approx(50.0)
    assert status["policy_band"] == "review"


def test_publish_writes_consumed_percentage_metric():
    cw = FakeCloudWatch(requests=0, errors=0)
    publish({"budget_consumed_percent": 12.5}, "prod", cw)
    metric = cw.puts[0]["MetricData"][0]
    assert metric["MetricName"] == "ErrorBudgetConsumedPercent" and metric["Value"] == 12.5
    cw.puts.clear()
    publish({"budget_consumed_percent": None}, "prod", cw)
    assert cw.puts[0]["MetricData"][0]["Value"] == 100.0
