"""Guarded live failure-injection drill for a non-production or approved game-day environment.

It stops one running API task (and optionally forces an RDS failover), then measures how long the
service takes to return to its desired task count with healthy targets, and whether the readiness
endpoint recovers. Nothing runs unless every safety condition below is met:

  * ALLOW_CHAOS=true is set in the environment running the drill;
  * --environment is given and matches the service name suffix;
  * --confirm is exactly CHAOS-<environment>.

Without --execute it only prints the plan. Run it from an operator workstation with AWS credentials
for the target account, never from CI.
"""
import argparse
import json
import os
import sys
import time
import urllib.request


def confirmation_token(environment: str) -> str:
    return f"CHAOS-{environment}"


def check_guards(args: argparse.Namespace, env: dict[str, str]) -> list[str]:
    problems = []
    if env.get("ALLOW_CHAOS") != "true":
        problems.append("set ALLOW_CHAOS=true to permit fault injection")
    if not args.environment:
        problems.append("--environment is required")
    elif not args.service.endswith(f"-{args.environment}"):
        problems.append("--service must end with -<environment>")
    if args.confirm != confirmation_token(args.environment or ""):
        problems.append(f"--confirm must be exactly {confirmation_token(args.environment or '')}")
    return problems


def readiness_ok(base_url: str) -> bool:
    if not base_url.startswith("https://"):
        return False  # the drill only talks to HTTPS endpoints
    try:
        # The base URL is operator-supplied and restricted to https:// above.
        with urllib.request.urlopen(f"{base_url.rstrip('/')}/health/ready", timeout=5) as response:  # nosec B310
            return response.status == 200
    except OSError:
        return False


def build_report(started: float, recovered: float | None, desired: int, healthy_after: int,
                 ready_after: bool, target: str) -> dict:
    return {
        "experiment": target,
        "recovered": recovered is not None and healthy_after >= desired and ready_after,
        "seconds_to_recover": None if recovered is None else round(recovered - started, 1),
        "desired_tasks": desired,
        "healthy_targets_after": healthy_after,
        "readiness_after": ready_after,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cluster", required=True)
    parser.add_argument("--service", required=True)
    parser.add_argument("--environment", default="")
    parser.add_argument("--base-url", required=True, help="HTTPS base URL of the API for readiness checks")
    parser.add_argument("--confirm", default="")
    parser.add_argument("--rds-instance", default="", help="optional: also force an RDS Multi-AZ failover")
    parser.add_argument("--timeout", type=int, default=600, help="seconds to wait for recovery")
    parser.add_argument("--execute", action="store_true", help="actually inject the failure")
    args = parser.parse_args(argv)

    problems = check_guards(args, dict(os.environ))
    if problems:
        print(json.dumps({"refused": problems}, indent=2))
        return 2

    import boto3  # imported here so the guard tests do not need AWS SDK configuration

    ecs = boto3.client("ecs")
    plan = {"cluster": args.cluster, "service": args.service, "stop_one_task": True,
            "rds_failover": bool(args.rds_instance)}
    if not args.execute:
        print(json.dumps({"dry_run": True, "plan": plan}, indent=2))
        return 0

    service = ecs.describe_services(cluster=args.cluster, services=[args.service])["services"][0]
    desired = service["desiredCount"]
    running = ecs.list_tasks(cluster=args.cluster, serviceName=args.service, desiredStatus="RUNNING")["taskArns"]
    if not running:
        print(json.dumps({"refused": ["no running tasks to stop"]}, indent=2))
        return 2

    started = time.time()
    ecs.stop_task(cluster=args.cluster, task=running[0], reason="chaos drill")
    if args.rds_instance:
        boto3.client("rds").reboot_db_instance(DBInstanceIdentifier=args.rds_instance, ForceFailover=True)

    recovered = None
    healthy = 0
    ready = False
    deadline = started + args.timeout
    while time.time() < deadline:
        time.sleep(15)
        services = ecs.describe_services(cluster=args.cluster, services=[args.service])["services"][0]
        healthy = services["runningCount"]
        ready = readiness_ok(args.base_url)
        if healthy >= desired and ready:
            recovered = time.time()
            break

    report = build_report(started, recovered, desired, healthy, ready, "stop-one-task"
                          + ("+rds-failover" if args.rds_instance else ""))
    print(json.dumps(report, indent=2))
    return 0 if report["recovered"] else 1


if __name__ == "__main__":
    sys.exit(main())
