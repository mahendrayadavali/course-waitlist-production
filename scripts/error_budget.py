"""Error-budget calculator for the availability SLO in SLO.md.

Reads ALB request and target-5xx counts over a rolling window from CloudWatch, converts them into
budget consumption and maps that to the policy bands in SLO.md. With --publish it writes the
consumed percentage as a CloudWatch metric so that dashboards and alarms can act on it.

Run as `python -m scripts.error_budget --load-balancer <arn-suffix> [--publish]`.
"""
import argparse
import json
import math
import sys
from datetime import datetime, timedelta, UTC

METRIC_NAMESPACE = "course-waitlist/SLO"


def budget_status(total_requests: int, bad_requests: int, slo_target: float = 0.999) -> dict:
    """Return consumption of the error budget and the SLO.md policy band it falls into."""
    if not 0 < slo_target < 1:
        raise ValueError("slo_target must be between 0 and 1 exclusive")
    # Round away binary floating-point noise (for example 1 - 0.999) so band edges are exact.
    allowed_bad = round(total_requests * (1 - slo_target), 9)
    if allowed_bad > 0:
        consumed = bad_requests / allowed_bad * 100
    else:
        consumed = 0.0 if bad_requests == 0 else math.inf
    if consumed >= 100:
        band = "freeze"            # non-emergency production changes frozen (SLO.md)
    elif consumed >= 75:
        band = "sre-review"        # SRE review and mitigation for high-risk releases
    elif consumed >= 50:
        band = "review"            # review reliability trends and change volume
    else:
        band = "normal"
    return {
        "total_requests": total_requests,
        "bad_requests": bad_requests,
        "slo_target": slo_target,
        "budget_consumed_percent": None if math.isinf(consumed) else round(consumed, 3),
        "budget_remaining_percent": 0.0 if math.isinf(consumed) else round(max(0.0, 100 - consumed), 3),
        "policy_band": band,
    }


def _sum_metric(cloudwatch, namespace: str, name: str, load_balancer: str, start, end) -> int:
    response = cloudwatch.get_metric_statistics(
        Namespace=namespace,
        MetricName=name,
        Dimensions=[{"Name": "LoadBalancer", "Value": load_balancer}],
        StartTime=start,
        EndTime=end,
        Period=int((end - start).total_seconds()),
        Statistics=["Sum"],
    )
    return int(sum(point["Sum"] for point in response["Datapoints"]))


def collect(load_balancer: str, window_days: int, now: datetime | None = None, cloudwatch=None) -> dict:
    if cloudwatch is None:
        import boto3
        cloudwatch = boto3.client("cloudwatch")
    end = now or datetime.now(UTC)
    start = end - timedelta(days=window_days)
    total = _sum_metric(cloudwatch, "AWS/ApplicationELB", "RequestCount", load_balancer, start, end)
    bad = _sum_metric(cloudwatch, "AWS/ApplicationELB", "HTTPCode_Target_5XX_Count", load_balancer, start, end)
    status = budget_status(total, bad)
    status.update({"window_days": window_days, "measured_at": end.isoformat(), "load_balancer": load_balancer})
    return status


def publish(status: dict, environment: str, cloudwatch) -> None:
    consumed = status["budget_consumed_percent"]
    cloudwatch.put_metric_data(
        Namespace=METRIC_NAMESPACE,
        MetricData=[{
            "MetricName": "ErrorBudgetConsumedPercent",
            "Dimensions": [{"Name": "Environment", "Value": environment}],
            "Value": 100.0 if consumed is None else float(consumed),
            "Unit": "Percent",
        }],
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--load-balancer", required=True, help="ALB arn_suffix, for example app/name/abc")
    parser.add_argument("--window-days", type=int, default=30)
    parser.add_argument("--environment", default="prod")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args(argv)
    import boto3
    cloudwatch = boto3.client("cloudwatch")
    status = collect(args.load_balancer, args.window_days, cloudwatch=cloudwatch)
    print(json.dumps(status, indent=2))
    if args.publish:
        publish(status, args.environment, cloudwatch)
    return 0


if __name__ == "__main__":
    sys.exit(main())
