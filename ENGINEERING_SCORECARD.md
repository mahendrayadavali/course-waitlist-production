# Engineering scorecard — AWS production-oriented baseline

Scores below distinguish **implemented engineering controls** from **operationally proven maturity**. A design or Terraform resource is not counted as a live control until deployed, tested and owned.

## Artifact / implementation maturity

| Dimension | Baseline score | Evidence in repository | Remaining proof |
|---|---:|---|---|
| Domain correctness | 8.5/10 | FIFO/skip-retain policy, PostgreSQL row locks, unique/check constraints, expanded service/API tests; PostgreSQL concurrency cases wired into CI | Obtain green hosted PostgreSQL concurrency run and sustained contention evidence |
| Application architecture | 8.5/10 | FastAPI, Pydantic, SQLAlchemy, service boundary, telemetry instrumentation | API contract and performance tests at production-like load |
| Data integrity | 8.5/10 | Foreign keys, unique/check constraints, Alembic, row-level transaction locks | Restore and concurrency evidence |
| SDLC / CI | 8.5/10 | CI workflow provisions PostgreSQL 16; unit/API tests use isolated SQLite; PostgreSQL concurrency tests now explicitly receive TEST_POSTGRES_URL; lint, type, security, Docker and Terraform jobs configured | Green hosted workflow on protected branch; capture results for all quality and Terraform jobs |
| CD / release engineering | 8.5/10 | GitHub OIDC workflow, immutable SHA tags, ECS circuit breaker, post-deploy smoke hook | Configure protected environment approvals and run staged rollback |
| Cloud architecture | 8.5/10 | ECS Fargate, ALB, RDS Multi-AZ, Cognito, WAF, Secrets Manager, CloudWatch, autoscaling | Review/apply Terraform in AWS and validate cost/capacity |
| Security / DevSecOps | 8/10 | Cognito MFA, separate app/migration DB roles, TLS verification, WAF, non-root image, scans | Pin collector and actions by digest/SHA, threat model, penetration test, formal access review |
| **Observability** | **9/10** | Structured JSON logs with request/trace/span IDs; OpenTelemetry FastAPI/SQLAlchemy tracing; OTLP metrics; ADOT sidecar; X-Ray; CloudWatch EMF; dashboard; SLO burn alerts; SNS | Deploy, verify trace/metric ingestion, tune sampling/cardinality, test alert delivery |
| **SRE / reliability** | **9/10** | 99.9% candidate SLO; fast/slow burn alarms; CPU/request autoscaling; ALB/RDS/ECS alarms; Multi-AZ RDS; backups; circuit-breaker rollback; RDS events; recovery/incident runbooks and quarterly DR drill plan | Run load/soak, failover, restore, AZ interruption and rollback exercises; approve measured RPO/RTO |
| **Operational governance** | **9/10** | Service catalog, CODEOWNERS, PR controls, change policy, independent production approval guidance, incident roles/severity, postmortem template, readiness checklist and evidence register | Replace TBD owners, configure GitHub protection/reviewers, staff on-call, test escalation and obtain sign-offs |

## Updated test and quality ranking

| Rank | Area | Score | Current evidence |
|---:|---|---:|---|
| 1 (tie) | Observability | 9.0/10 | Instrumentation and alarms implemented; live ingestion/alert delivery not yet proven |
| 1 (tie) | SRE / reliability | 9.0/10 | SLOs, burn alerts, resilience controls and DR plans implemented; exercises pending |
| 1 (tie) | Operational governance | 9.0/10 | Governance artifacts and control guidance implemented; owners and sign-offs pending |
| 4 (tie) | Domain correctness | 8.5/10 | Full suite passes including PostgreSQL concurrency tests (see `VALIDATION_STATUS.md`) |
| 4 (tie) | Application architecture | 8.5/10 | API/service separation, persistence and telemetry code in place; production load proof pending |
| 4 (tie) | Data integrity | 8.5/10 | Constraints, migrations and row-locking logic implemented; PostgreSQL test run and restore evidence pending |
| 4 (tie) | SDLC / CI | 8.5/10 | CI now explicitly wires PostgreSQL integration tests; hosted workflow has not yet run |
| 4 (tie) | CD / release engineering | 8.5/10 | OIDC deploy and smoke-test workflow configured; staged deployment/rollback pending |
| 4 (tie) | Cloud architecture | 8.5/10 | Terraform architecture defined; fmt/validate/plan and AWS review pending |
| 10 | Security / DevSecOps | 8.0/10 | Core controls implemented; independent threat review and penetration testing pending |

These are implementation-baseline rankings, not a claim of live production readiness. Current test and CI results are recorded only in `VALIDATION_STATUS.md`.

## Overall interpretation

The three requested workstreams now have **9/10 implementation-baseline scores**. These scores mean the engineering controls and operating mechanisms are represented in code, Terraform and governance artifacts. They do **not** mean the service has achieved 9/10 live operational maturity.

Live operational maturity remains **pending deployment and evidence**. This environment has not run Terraform against an AWS account, hosted GitHub Actions, PostgreSQL concurrency/load tests, CloudWatch/X-Ray ingestion, SNS delivery, a production failover or a restore drill. No evidence should be fabricated to close those gaps.

## Evidence-based exit criteria for operational 9/10

1. Terraform plan reviewed and applied in non-production; production change independently approved.
2. OpenTelemetry traces and metrics verified in AWS; request ID → trace ID → database span correlation demonstrated.
3. CloudWatch dashboard and every critical alarm verified using controlled non-production fault injection; SNS delivery acknowledged.
4. SLO/error-budget definitions approved by the business owner and reviewed monthly.
5. Load/soak tests pass at agreed peak plus headroom; autoscaling and database connection budgets verified.
6. PostgreSQL concurrency tests pass with zero over-capacity and duplicate-registration invariant violations.
7. RDS point-in-time restore and Multi-AZ failover exercises meet approved RPO/RTO.
8. ECS unhealthy deployment rollback and post-deploy smoke checks exercised successfully.
9. Named owners, staffed on-call rota, independent production reviewers and escalation contacts are active and tested.
10. Quarterly access reviews, DR exercises, incident reviews and corrective-action closure are evidenced in the controlled repository.

## Assessment after remediation (2026-12-12)

This section supersedes the baseline table above for scoring. The rubric is the same: a score counts only controls that the repository demonstrates. Live proof is listed separately.

| Area | Before | After | What changed |
|---|---:|---:|---|
| Testing | 6.5 | 8.5 | Tests cover PostgreSQL concurrency, JWT verification, invariants and fault injection; coverage gate 80% (measured 89%, see `VALIDATION_STATUS.md`) |
| Build and packaging | 6.0 | 8.5 | Hash-pinned lock files; Dockerfile installs only from the lock; RDS CA bundle checked against a SHA-256 |
| CI | 6.0 | 8.5 | Build once, Trivy gate on fixable HIGH/CRITICAL, `terraform fmt -check`, `validate`, checkov gate, pinned action SHAs |
| CD and release | 5.5 | 8.5 | Deploys the scanned image (no rebuild); gated migration task; smoke test with automatic rollback; optional read-load check; deploy concurrency lock |
| Infrastructure as code | 6.5 | 8.5 | checkov: 0 failed, 223 passed, 9 suppressed with written justifications; KMS CMK; encrypted and private ALB logs; WAF logging; tightened security groups |
| Security / DevSecOps | 5.5 | 8.0 | Read-only container filesystem; trusted-proxy range; WAF Log4j/known-bad-inputs rules; header redaction; roster visibility restricted; checksum-verified CA bundle |
| Observability | 7.0 | 8.0 | Route-template fix verified live; invariant violation alarm and missing-job alarm; logs encrypted with CMK, 365-day retention |
| SRE / reliability | 6.0 | 7.5 | Automated correctness checks every five minutes; automatic rollback; transcript updates lock only affected offerings |
| Governance | 5.0 | 5.0 | No change possible from the repository (see gaps) |
| Documentation | 8.0 | 8.5 | README, RUNBOOK, SECURITY and SLO updated for the new controls |

**Estimated overall after remediation: about 8.1 out of 10.** That is below 9.5, and the gap is real. The remaining points depend on evidence that this repository cannot produce.

### Still open (not fixable in code)

The planned steps to close these, and which of them need a live AWS account, are in `GOVERNANCE_SRE_ROADMAP.md`. They are not implemented in this demo setup.

1. **Live proof.** No hosted CI run, no `terraform plan` or `apply`, no image build with Docker, no Trivy run, no pipeline run, no alarm test, no SNS delivery test. Each of these must be done in the real environment.
2. **Owners and approvals.** CODEOWNERS and `SERVICE_CATALOG.md` name the sole maintainer. Roles that need a real organisation (business owner, on-call rota, independent reviewers) are marked as not assigned rather than invented. Branch protection and production reviewers are GitHub settings, not repository files.
3. **Digests.** The Python base image is pinned by digest (Dependabot updates it). The ADOT collector image is still pinned by tag only.
4. **Per-route latency alarm.** Route-level latency needs metric dimensions confirmed in CloudWatch after the first deploy.
5. **Exercises.** Load, failover, restore and rollback drills (DR_DRILL.md) have not been run.
6. **Readonly root filesystem.** Enabled in Terraform but not run in a container. A write to a root path would fail at runtime.
7. **Workflow linting.** Done: actionlint runs in CI (`workflow-lint` job, checksum-verified binary).
8. **Terraform linting.** Done: tflint with the recommended preset and AWS ruleset runs in the `terraform` job.

### Evidence available now

- `pytest`: full suite passes on SQLite and PostgreSQL 16, coverage 89% (see `VALIDATION_STATUS.md`).
- `ruff`, `mypy`, `bandit`: clean. `pip-audit` on the installed environment: no known vulnerabilities.
- `terraform fmt -check` and `terraform validate` (Terraform 1.10.5): pass.
- `checkov`: 0 failed, 223 passed, 9 suppressed with justifications.
- Live API smoke test: enrollment, waitlist position, snapshot and routing verified.
- Invariant job: 0 violations on a clean database; detects an injected over-capacity row (exit 1).

## Delivery and reliability additions (2026-12-12)

| Concept | Implemented in repository | Still needs live evidence |
|---|---|---|
| DORA metrics | Each production deploy attempt writes a `deployment-record` artifact (`scripts/deployment_record.py`); `scripts/dora.py` computes deployment frequency, lead time, change-failure rate and time to restore | At least one month of real deployment records |
| Progressive delivery | CodeDeploy blue/green for ECS with a 10% canary for five minutes, automatic rollback on the ALB 5xx and fast-burn alarms; rollback redeploys the previous revision; feature flag kill switch (`enrollment_writes`) | First rollout (service replacement), a real canary rollback test |
| Error-budget tracking | Hourly `scripts/error_budget.py` publishes `ErrorBudgetConsumedPercent`; alarms at 75% and 100% | Budget values from real traffic; the freeze is advisory until release tooling enforces it |
| Failure injection | In-process fault tests in CI (`tests/test_chaos.py`): database outage, commit failure mid-enrollment, retry after transient failure; guarded live drill (`scripts/chaos_drill.py`) | A completed game-day drill with recorded results |

Verification in this repository: the full test suite passes including PostgreSQL (see `VALIDATION_STATUS.md`), checkov has 0 failures, Terraform validates and is formatted, and the static checks are clean. Nothing in this section has been exercised against AWS or GitHub.
