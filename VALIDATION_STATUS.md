# Validation Status — 2026-12-12 (PostgreSQL CI wiring update)

## Passed locally
- `python -m pytest -q`: **22 passed, 2 skipped**.
- Python compilation: `python -m compileall -q app tests`.
- Unit/API tests run against a fresh in-memory SQLite database per test, independent of any configured developer or CI PostgreSQL database.
- The two PostgreSQL-specific tests are deliberately skipped locally unless `TEST_POSTGRES_URL` is supplied.

## PostgreSQL integration test wiring
- CI now starts PostgreSQL 16 as a service and sets `TEST_POSTGRES_URL` explicitly.
- CI keeps ordinary unit/API tests on SQLite, avoiding destructive schema creation against the shared PostgreSQL service.
- The PostgreSQL integration test module creates its own SQLAlchemy engine and independent sessions for concurrent workers.
- Tests cover 18 concurrent enrollment attempts against three seats, capacity invariants, FIFO promotion, and skip-and-retain behavior for temporarily ineligible waiters.
- Cleanup is protected by `finally` blocks and deletes only test-specific records.

## Not yet verified in this local workspace
- PostgreSQL integration tests: not executed because no PostgreSQL server/container runtime or `TEST_POSTGRES_URL` is available here. They are now enabled in hosted CI when the workflow runs.
- Hosted GitHub Actions result: pending an actual push/PR run.
- Terraform fmt/init/validate/plan: Terraform/OpenTofu is not installed in this workspace.
- AWS deployment and live CloudWatch/ADOT/X-Ray telemetry: no AWS CLI, Docker, credentials, or deployment role is available.
- Ruff/mypy/security/dependency-audit checks: not claimed as passed.

## Run locally
```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

## Run PostgreSQL integration tests
```bash
export TEST_POSTGRES_URL='postgresql+psycopg://USER:PASSWORD@HOST:5432/TEST_DB'
python -m pytest -q tests/test_service_postgres.py
```

Use a dedicated disposable database only. Never point integration tests at production data.
