# Validation status

This is the single source of truth for what has been verified. Other documents link here instead of repeating numbers.

Last updated: 2026-12-13, branch `assessment-polish`.

## Verified locally (Python 3.13, PostgreSQL 16)

| Check | Command | Result |
|---|---|---|
| Unit, API and PostgreSQL concurrency tests | `coverage run -m pytest -q` with `TEST_POSTGRES_URL` set | **68 passed, 0 skipped** |
| Unit and API tests without PostgreSQL | `python -m pytest -q` | 66 passed, 2 skipped (the PostgreSQL tests) |
| Coverage | `coverage report` | 89% (CI gate: 80%) |
| Migrations | `alembic upgrade head` on an empty PostgreSQL 16 database | Pass |
| Lint | `ruff check .` | Clean |
| Types | `mypy app --ignore-missing-imports` | Clean |
| Static security | `bandit -q -r app` | No findings |

The PostgreSQL tests run 18 concurrent enrollment attempts against three seats and check capacity, FIFO promotion and skip-and-retain behaviour against real row locks.

## Verified in hosted CI (GitHub Actions, `main`)

- `quality` job (tests including PostgreSQL 16 service, lint, types, security, dependency audit): **pass**.
- `terraform` job (`fmt -check`, `validate`, checkov): **pass**.
- `image` job: failed on 2026-12-12 because the pinned `aquasecurity/trivy-action` v0.28.0 depends on `setup-trivy@v0.2.1`, which no longer exists upstream. Fixed on this branch by pinning v0.36.0 by commit SHA. With the scanner working again, it found 9 fixable HIGH Debian CVEs in the base image (glibc, OpenSSL, zstd). The Dockerfile now applies Debian security updates at build time.

## Not verified (needs a real AWS account)

- `terraform plan` / `apply`, cost review.
- Live CloudWatch, ADOT and X-Ray telemetry, SNS alert delivery.
- Load, soak, failover, restore and rollback drills (`DR_DRILL.md`).
- Penetration test and threat-model review.

None of these are claimed as done anywhere in this repository.

## Reproduce

```bash
python -m pip install -r requirements-dev.lock
export AUTH_REQUIRED=false
export TEST_POSTGRES_URL='postgresql+psycopg://USER:PASSWORD@HOST:5432/TEST_DB'  # disposable DB only
coverage run -m pytest -q && coverage report
ruff check . && mypy app --ignore-missing-imports && bandit -q -r app
```

Never point the integration tests at a database that holds real data.
