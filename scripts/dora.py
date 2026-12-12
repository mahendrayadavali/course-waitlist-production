"""DORA metrics from deployment records (see scripts/deployment_record.py).

  * Deployment frequency: successful or rolled-back production deployments per day.
  * Lead time for changes: median time from commit to production for successful deployments.
  * Change failure rate: share of deployments that were rolled back or failed.
  * Time to restore: median time from a failed deployment to restored service.

Usage: python -m scripts.dora --records-dir <folder of record JSON files> --window-days 30
"""
import argparse
import json
import statistics
import sys
from datetime import datetime, timedelta, UTC
from pathlib import Path


def _parse(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def summarise(records: list[dict], window_days: int, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    start = now - timedelta(days=window_days)
    in_window = [r for r in records if start <= _parse(r["deployed_at"]) <= now]
    deployments = [r for r in in_window if r["outcome"] in {"success", "rolled_back", "failed"}]
    succeeded = [r for r in deployments if r["outcome"] == "success"]
    failed = [r for r in deployments if r["outcome"] != "success"]

    lead_times = [(_parse(r["deployed_at"]) - _parse(r["commit_time"])).total_seconds() / 3600
                  for r in succeeded]
    restore_minutes = [(_parse(r["restored_at"]) - _parse(r["deployed_at"])).total_seconds() / 60
                       for r in failed if r.get("restored_at")]

    def median(values):
        return round(statistics.median(values), 2) if values else None

    return {
        "window_days": window_days,
        "deployments": len(deployments),
        "deployment_frequency_per_day": round(len(deployments) / window_days, 3),
        "lead_time_hours_median": median(lead_times),
        "change_failure_rate_percent": round(len(failed) / len(deployments) * 100, 2) if deployments else None,
        "time_to_restore_minutes_median": median(restore_minutes),
        "unrestored_failures": len(failed) - len(restore_minutes),
    }


def load_records(folder: Path) -> list[dict]:
    records = []
    for path in sorted(folder.glob("*.json")):
        records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--records-dir", required=True, type=Path)
    parser.add_argument("--window-days", type=int, default=30)
    args = parser.parse_args(argv)
    print(json.dumps(summarise(load_records(args.records_dir), args.window_days), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
