# Engineering change and verification record

## Source project
The transformation began from the supplied `course-waitlist-main.zip`, which contained a single-offering in-memory Python service, unit tests and a design/AI-use record.

## Scope approved for this evolution
I chose to take the project beyond the original in-memory brief and evolve it into an AWS production-oriented application, using AI assistance for drafting and review. This supersedes the earlier assessment's in-memory/no-database limitation.

## Major engineering decisions
- Preserved FIFO waitlist and skip-and-retain semantics.
- Replaced in-process locking as the system-wide concurrency boundary with PostgreSQL row-level locks and database uniqueness constraints.
- Added FastAPI/Pydantic API contracts and SQLAlchemy persistence.
- Added Cognito JWT authentication and Admin/self-service authorization.
- Chose ECS Fargate rather than EKS to avoid unnecessary Kubernetes operations.
- Added Terraform, RDS, ALB/HTTPS, WAF, Cognito, ECR, ECS, Secrets Manager, CloudWatch and autoscaling.
- Added a dedicated privileged one-off migration task; application tasks use a separate restricted DB role.
- Added GitHub Actions quality gates and an OIDC-based ECS deployment workflow.
- Added operational, security, design and SLO documentation.

## Verification performed in this environment

> Historical record from the first AI-assisted pass. Current, re-run results are in `VALIDATION_STATUS.md` and supersede the "not run" lines below.

- Python source compilation: passed.
- SQLite functional smoke test: passed for enroll, waitlist, drop and promotion.
- SQLite policy smoke test: passed for skip-and-retain of an ineligible waiter.
- Terraform validation: not run; Terraform CLI is unavailable in this environment.
- Full pytest suite: not run; the environment cannot download missing packages and lacks Docker/PostgreSQL.
- AWS deployment: not run; no AWS account credentials or infrastructure access were supplied.
- Hosted GitHub Actions: not run; the repository has not been connected to a GitHub remote.

## Required candidate/operator verification
- [ ] Run `pip install -r requirements-dev.txt`.
- [ ] Run `ruff check .`, `mypy app --ignore-missing-imports`, `alembic upgrade head`, `coverage run -m pytest`, `bandit -q -r app`, and `pip-audit -r requirements.txt`.
- [ ] Run `terraform fmt -recursive` and `terraform validate` with a real Terraform CLI.
- [ ] Review `terraform plan`, cost estimate, IAM policies, security groups and WAF behavior.
- [ ] Run PostgreSQL concurrency tests against a real PostgreSQL instance.
- [ ] Run load, soak, failover and restore tests.
- [ ] Complete privacy/security review and penetration testing.
- [ ] Confirm SLOs, alert routing, incident ownership, RPO and RTO with service owners.


## Observability, SRE and governance uplift (December 2026)
- Added OpenTelemetry SDK trace and metric export from FastAPI and SQLAlchemy to the AWS Distro for OpenTelemetry (ADOT) ECS sidecar.
- Added application request counters/latency histograms and business enrollment/promotion counters; structured logs now include request, trace and span identifiers.
- Added AWS X-Ray/CloudWatch EMF export through the ADOT ECS default collector configuration, CloudWatch dashboard widgets, SNS notification topic/subscription option, ALB target latency/health, ECS CPU/memory, RDS connections/storage/CPU alarms, SLO fast/slow burn metric-math alarms, and RDS event subscription.
- Added ECS request-per-target autoscaling alongside CPU target tracking, and a post-deployment health smoke script. Tightened secret separation: ECS execution role injects app DB credentials, while the API task role has no Secrets Manager read permission.
- Added SLO/error-budget policy, service catalog, change management, incident response policy, postmortem template, access-review record, operational readiness checklist and quarterly DR drill plan.
- Added CODEOWNERS and pull-request/incident templates, plus a k6 staging read-load profile.
- Updated the engineering scorecard to 9/10 for Observability, SRE and Operational Governance at the implementation-baseline level only.

## Additional verification in this environment

> Historical. See `VALIDATION_STATUS.md` for current results.

- Python compilation: passed after the uplift.
- GitHub workflow, Dependabot, Compose and incident issue-template YAML parsing: passed.
- Shell syntax validation for migration and post-deployment smoke scripts: passed.
- Terraform CLI is unavailable; Terraform fmt/validate/plan were not run.
- Full pytest collection could not run because required dependencies are absent in this runtime and package installation could not reach the package index. No claim of a green test suite or live telemetry delivery is made.
- No AWS deployment, SNS delivery test, X-Ray trace inspection, load test, restore, failover, on-call drill or governance sign-off has been executed.
