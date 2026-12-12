"""Scheduled job: verify enrollment invariants and emit one JSON log line per violation.

Run as `python -m scripts.check_invariants` from the application image. Exits 1 on any violation so
that a failed scheduled task is visible in ECS, and so CloudWatch metric filters can alert on
the `invariant_violation` event.
"""
import json
import sys

from app.db import SessionLocal
from app.invariants import find_violations


def main() -> int:
    db = SessionLocal()
    try:
        violations = find_violations(db)
    finally:
        db.close()
    for violation in violations:
        print(json.dumps({"event": "invariant_violation", **violation}), flush=True)
    print(json.dumps({"event": "invariant_check", "violations": len(violations)}), flush=True)
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
