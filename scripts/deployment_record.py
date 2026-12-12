"""Write one JSON record per production deployment attempt, for DORA metrics.

The deploy workflow calls this at the end of every run (even on failure) and uploads the file as
an artifact. The record captures what DORA needs: when the commit was made, when it reached
production, what the outcome was and when service was restored after a rollback.
"""
import argparse
import json
import sys
from datetime import datetime, UTC

OUTCOMES = {"success", "rolled_back", "failed"}


def build_record(*, commit_sha: str, commit_time: str, deployed_at: str, outcome: str,
                 restored_at: str | None, run_id: str) -> dict:
    if outcome not in OUTCOMES:
        raise ValueError(f"outcome must be one of {sorted(OUTCOMES)}")
    if outcome == "rolled_back" and not restored_at:
        raise ValueError("a rolled_back record needs restored_at")
    return {
        "run_id": run_id,
        "commit_sha": commit_sha,
        "commit_time": commit_time,
        "deployed_at": deployed_at,
        "outcome": outcome,
        "restored_at": restored_at,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit-sha", required=True)
    parser.add_argument("--commit-time", required=True, help="ISO-8601 commit timestamp")
    parser.add_argument("--deployed-at", default="", help="ISO-8601; defaults to now")
    parser.add_argument("--outcome", required=True, choices=sorted(OUTCOMES))
    parser.add_argument("--restored-at", default=None)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    deployed = args.deployed_at or datetime.now(UTC).isoformat()
    record = build_record(commit_sha=args.commit_sha, commit_time=args.commit_time, deployed_at=deployed,
                          outcome=args.outcome, restored_at=args.restored_at, run_id=args.run_id)
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
