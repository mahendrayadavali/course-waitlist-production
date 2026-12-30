# Validation status

This is the single source of truth for what has been verified. Other documents link here instead of repeating numbers.

Last updated: 2026-12-13, branch `next-level-hardening`.

## Verified locally (Python 3.13, PostgreSQL 16)

| Check | Command | Result |
|---|---|---|
| Unit, API, property-based and PostgreSQL concurrency tests | `coverage run -m pytest -q` with `TEST_POSTGRES_URL` set | **75 passed, 0 skipped** |
| Coverage | `coverage report` | 90% (CI gate: 80%) |
| Migrations | `alembic upgrade head`, `downgrade 0001_initial`, `upgrade head` on an empty PostgreSQL 16 database | Pass |
| Workflow lint | `actionlint` 1.7.12 | Clean |
| Terraform lint | `tflint` 0.66.0, recommended preset + AWS ruleset 0.50.0 | Clean |
| Lint | `ruff check .` | Clean |
| Types | `mypy app --ignore-missing-imports` | Clean |
| Static security | `bandit -q -r app` | No findings |

The PostgreSQL tests run 18 concurrent enrollment attempts against three seats and check capacity, FIFO promotion and skip-and-retain behaviour against real row locks.

The property-based test (`tests/test_properties.py`, Hypothesis) runs 400 random sequences of enroll, drop and transcript updates against a reference model. It was checked by planting bugs: reversing promotion order, promoting ineligible waiters, and removing the capacity stop were each caught.

## Verified in hosted CI (GitHub Actions, `main`)

- `quality` job (tests including PostgreSQL 16 service, lint, types, security, dependency audit): **pass**.
- `terraform` job (`fmt -check`, `validate`, checkov): **pass**.
- `image` job (build once, Trivy scan failing on fixable HIGH/CRITICAL findings): **pass** since 13 Dec 2026. It had failed on 2026-12-12 because the pinned `aquasecurity/trivy-action` v0.28.0 depended on `setup-trivy@v0.2.1`, which no longer exists upstream; it is now pinned to v0.36.0 by commit SHA. With the scanner working again, it found 9 fixable HIGH Debian CVEs in the base image (glibc, OpenSSL, zstd), which the Dockerfile now clears at build time.
- `Deploy to ECS` workflow: skipped while the repository's AWS deployment variables are unset, since no AWS account is connected to this repository.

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
