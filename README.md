# Course Waitlist — AWS production-oriented reference implementation

A FastAPI service for course offerings, learner prerequisites, FIFO waitlists and atomic seat promotion. The original in-memory implementation has been evolved into a PostgreSQL-backed service designed for AWS ECS Fargate.

## Architecture

- **API:** FastAPI, Pydantic validation, synchronous SQLAlchemy sessions.
- **Persistence:** Amazon RDS for PostgreSQL; Alembic schema migrations.
- **Concurrency:** each enrollment/drop locks the offering row with `SELECT ... FOR UPDATE`; the transaction covers capacity checks, registration changes and promotion. A unique `(offering_id, learner_id)` constraint prevents duplicate registrations.
- **Identity:** Amazon Cognito access tokens (RS256/JWKS); Admins group can manage offerings and learner transcripts. Learners can only enroll/drop their own record; the learner ID must equal the Cognito `sub`.
- **Compute:** ECS Fargate behind an Application Load Balancer.
- **Network:** public ALB, private ECS tasks, isolated database subnets, security-group-only DB ingress.
- **Security:** HTTPS listener with ACM certificate, AWS WAF managed common rules and IP rate limit, non-root container, immutable ECR tags, RDS-managed master secret in Secrets Manager, least-privilege task role.
- **Observability:** structured JSON logs with request/trace/span correlation, OpenTelemetry FastAPI/SQLAlchemy instrumentation, ADOT ECS sidecar, AWS X-Ray traces, CloudWatch EMF application metrics, CloudWatch operations dashboard, Prometheus diagnostic endpoint.
- **SRE:** 99.9% candidate SLO, fast/slow error-budget burn alarms, ALB/ECS/RDS alarms, CPU and request-based ECS scaling, Multi-AZ RDS, backups, deployment circuit-breaker rollback, RDS event notifications and quarterly DR exercise plan.
- **Operational governance:** service catalog, CODEOWNERS, PR checklist, change management, incident severity/roles, postmortem template, readiness checklist and evidence-based DR plan.
- **Alerting:** CloudWatch alarms publish to SNS; set `alarm_email` and confirm the SNS subscription before relying on notifications.
- **Delivery:** GitHub Actions CI and ECS deployment workflow using GitHub OIDC (no long-lived AWS access keys).

## Important production caveats

This is a production-oriented reference baseline, **not a claim of production certification or a substitute for an AWS account-specific security review**. Before handling real student records:

1. Complete a threat model, privacy/data-retention review and penetration test.
2. Configure a real DNS name and ACM certificate in the ALB region.
3. Configure Cognito user provisioning, MFA enrollment, Admin group membership, and map every learner record ID to the user's Cognito `sub`.
4. Configure GitHub OIDC trust policy restricted to this repository and the `main` branch/environment; scope the deploy role to this ECR repository and ECS service.
5. Store Terraform state in a dedicated encrypted S3 backend with versioning, state locking, restricted access and recovery testing. Do not commit state or plan files.
6. Run the migration as a controlled one-off ECS task before shifting traffic. Do not run Alembic automatically in every application replica.
7. Assign named on-call owners, set `alarm_email`, confirm SNS delivery, and test alarm routing. PagerDuty/Opsgenie integration requires an approved endpoint/subscription.
8. Replace all `TBD` owners in `SERVICE_CATALOG.md`, configure CODEOWNERS and protected production approvals, and complete `OPERATIONS_READINESS_CHECKLIST.md`.
9. Exercise the restore, failover and rollback scenarios in `DR_DRILL.md` and record evidence.
10. Approve the candidate SLOs and error-budget policy in `SLO.md` with the business owner.
11. Define and prove backup RPO/RTO with point-in-time restore and AZ/failure recovery tests.
12. Tune RDS capacity, ECS autoscaling, DB connection pools, WAF thresholds and cost controls using representative load tests.
13. Keep `/metrics` restricted to Admins; use the OTLP/ADOT pipeline as the primary telemetry export path.
14. Make clients send an `Idempotency-Key` header on enroll and drop (supported, optional today), and add a scheduled purge of `idempotency_keys` rows older than 24 hours.

The Terraform uses a production-oriented multi-AZ RDS configuration and NAT gateways in production. It creates billable AWS resources. Review `terraform plan` and expected cost before applying.

## Local development

Requirements: Docker Engine / Docker Compose.

```bash
cp .env.example .env
docker compose up --build
```

The Compose command runs the Alembic migration and starts the API. Local auth is disabled only in the Compose environment. Never set `AUTH_REQUIRED=false` in a deployed environment.

- API: http://localhost:8080
- OpenAPI: http://localhost:8080/docs
- Liveness: http://localhost:8080/health/live
- Readiness: http://localhost:8080/health/ready

To run the tests and checks locally:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL='postgresql+psycopg://waitlist:waitlist@localhost:5432/waitlist'
export AUTH_REQUIRED=false
alembic upgrade head
ruff check .
coverage run -m pytest
coverage report
bandit -r app
pip-audit -r requirements.txt
```

The PostgreSQL integration test validates concurrent enrollments against the real database locking behavior. Run it against PostgreSQL, not SQLite; SQLite does not implement PostgreSQL row locks. For staging load validation, use `k6 run tests/load/api_read_load.js` with `API_BASE_URL`, `ACCESS_TOKEN` and `OFFERING_ID` set.

## API

All `/v1` endpoints require a Cognito access token. Offering and transcript administration requires membership in the Cognito `Admins` group. Learner IDs are Cognito `sub` values.

| Method | Endpoint | Permission |
|---|---|---|
| POST | `/v1/offerings` | Admin |
| PUT | `/v1/learners` | Admin |
| POST | `/v1/offerings/{offering_id}/learners/{learner_id}/enroll` | Self or Admin |
| DELETE | `/v1/offerings/{offering_id}/learners/{learner_id}` | Self or Admin |
| GET | `/v1/offerings/{offering_id}` | Admin: full roster. Other authenticated users: seat counts, waitlist count and their own status/position only |
| GET | `/metrics` | Admin |

Enroll and drop accept an optional `Idempotency-Key` header (8–128 characters: letters, digits, `_`, `-`; a UUID works). A retry with the same key within 24 hours returns the original result with `"idempotent_replay": true`, even if the learner's state has changed since. Reusing a key for a different request returns 422. Keys are scoped per caller.

Example admin payloads:

```json
{
  "id": "CS201-2027S",
  "capacity": 30,
  "prerequisites": ["CS101"]
}
```

```json
{
  "id": "COGNITO_SUBJECT_UUID",
  "completed_courses": ["CS101"]
}
```

## AWS deployment

### 1. Prerequisites and state

- AWS account and an operator role with narrowly scoped provisioning permissions.
- Terraform >= 1.10, AWS CLI, Docker, and PostgreSQL client for operational verification.
- A registered domain and an ACM certificate in the same region as the ALB.
- A GitHub OIDC provider and narrowly scoped GitHub Actions deploy role.
- A dedicated S3 bucket for Terraform state, with versioning, server-side encryption and public access blocked.

Copy `terraform/backend.hcl.example` to `terraform/backend.hcl`, fill in the pre-created state bucket, and initialize:

```bash
cd terraform
cp backend.hcl.example backend.hcl
terraform init -backend-config=backend.hcl
terraform fmt -recursive
terraform validate
cd ..
```

Do not commit `backend.hcl`, state, plans, or secret files.

### 2. Create the application DB secret

Before Terraform, create a Secrets Manager secret containing a generated application password. Keep the JSON file outside the repository:

```json
{"username":"waitlist_app","password":"REPLACE_WITH_A_LONG_RANDOM_SECRET"}
```

```bash
aws secretsmanager create-secret \
  --name course-waitlist/prod/app-db \
  --secret-string file://app-db-secret.json
```

Record the returned ARN. The ECS execution role receives permission to inject only this secret as `DB_USERNAME` and `DB_PASSWORD` at task start. The application task role cannot call Secrets Manager. RDS creates and manages a separate master secret for the migration/DBA task.

### 3. Bootstrap ECR and push the image

Terraform needs an image reference to create ECS task definitions. Bootstrap the ECR repository first:

```bash
terraform -chdir=terraform apply -target=aws_ecr_repository.app \
  -var='container_image=bootstrap' \
  -var='acm_certificate_arn=arn:aws:acm:ap-south-1:111111111111:certificate/00000000-0000-0000-0000-000000000000' \
  -var='app_db_secret_arn=arn:aws:secretsmanager:ap-south-1:111111111111:secret:bootstrap'
```

Build and push an immutable bootstrap image:

```bash
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
REGION=ap-south-1
REPOSITORY=course-waitlist-prod
IMAGE="$ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com/$REPOSITORY:bootstrap"

aws ecr get-login-password --region "$REGION" | \
  docker login --username AWS --password-stdin "$ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com"
docker build -t "$IMAGE" .
docker push "$IMAGE"
```

### 4. Provision the database and run the controlled migration task

Set real values for the image, ACM certificate ARN and application secret ARN. First create the VPC/RDS dependencies:

```bash
terraform -chdir=terraform apply -target=aws_db_instance.db \
  -var="container_image=$IMAGE" \
  -var="acm_certificate_arn=YOUR_ACM_CERTIFICATE_ARN" \
  -var="app_db_secret_arn=YOUR_APP_DB_SECRET_ARN"
```

Then create the ECS cluster and the dedicated one-off migration task definition:

```bash
terraform -chdir=terraform apply -target=aws_ecs_cluster.app \
  -target=aws_ecs_task_definition.migration \
  -var="container_image=$IMAGE" \
  -var="acm_certificate_arn=YOUR_ACM_CERTIFICATE_ARN" \
  -var="app_db_secret_arn=YOUR_APP_DB_SECRET_ARN"
```

The deploy workflow runs `scripts/run_migration_task.sh` automatically before each rollout. The migration task has a separate IAM role that can read both the RDS-managed master secret and the application secret. The running API task does not receive that access. It creates/updates the restricted `waitlist_app` DB role, grants only required table/sequence permissions, and runs Alembic migrations. The script verifies the task stopped with exit code `0` before proceeding.

Finally, apply the complete stack:

```bash
terraform -chdir=terraform apply \
  -var="container_image=$IMAGE" \
  -var="acm_certificate_arn=YOUR_ACM_CERTIFICATE_ARN" \
  -var="app_db_secret_arn=YOUR_APP_DB_SECRET_ARN"
```

The full apply creates the ALB, HTTPS listener, WAF, Cognito, ECS service, CPU/request autoscaling, ADOT collector sidecar, CloudWatch log group/dashboard/alarms, SNS alert topic and RDS event subscription. Set `alarm_email` to a monitored on-call address and confirm the SNS email subscription. The ADOT collector image defaults to v0.51.0; for production, pin the approved image digest through `adot_collector_image`. The ADOT sidecar receives OTLP traces/metrics from the app; its bundled ECS default configuration exports traces to X-Ray and application metrics to CloudWatch EMF. See the [AWS ECS ADOT setup guide](https://aws-otel.github.io/docs/setup/ecs/) for the sidecar model. Targeted applies above are bootstrap steps only; use normal full plans/applies for ongoing changes.

### 5. GitHub deployment settings

CI builds the image once, scans it with Trivy (fails on fixable HIGH/CRITICAL findings) and uploads it as an artifact. The deploy workflow downloads that exact image, pushes it to ECR under its commit SHA, runs the migration task, deploys, runs the smoke test and rolls back if post-deploy checks fail. Nothing is rebuilt at deploy time.

Until `ECS_CLUSTER` is set, the deploy job is skipped rather than failing, so a repository with no AWS account connected keeps a clean `main`.

Set repository variables:
- `AWS_REGION`, `ECR_REPOSITORY` (for example `course-waitlist-prod`), `ECS_CLUSTER`, `ECS_SERVICE` (for example `course-waitlist-prod`)
- `MIGRATION_TASK_FAMILY` (`course-waitlist-prod-migration`)
- `MIGRATION_SUBNETS` (comma-separated private subnet IDs, from the `private_subnet_ids` output) and `MIGRATION_SECURITY_GROUP` (the `app_security_group_id` output)
- `API_BASE_URL` (HTTPS base URL, enables the smoke test and rollback)
- Optional: `RUN_POST_DEPLOY_LOAD_TEST=true`, `K6_OFFERING_ID`, and the secret `K6_ACCESS_TOKEN` for the read-load check
- `CODEDEPLOY_APP` and `CODEDEPLOY_DEPLOYMENT_GROUP` (Terraform outputs `codedeploy_application` and `codedeploy_deployment_group`)

Set the `production` environment secret `AWS_DEPLOY_ROLE_ARN`. The deploy role needs `ecr:*` push actions on the one repository, `kms:Encrypt`, `kms:GenerateDataKey*` and `kms:Decrypt` on the data key (the ECR repository is KMS-encrypted), `ecs:RegisterTaskDefinition`, `ecs:RunTask`, `ecs:DescribeTasks`, `ecs:DescribeTaskDefinition`, `ecs:DescribeServices`, `ecs:UpdateService`, `iam:PassRole` for the task and execution roles only, and `ecs:DescribeServices` on the service.

The deploy role also needs `codedeploy:CreateDeployment`, `codedeploy:GetDeployment`, `codedeploy:GetDeploymentGroup`, `codedeploy:GetApplicationRevision`, `codedeploy:RegisterApplicationRevision`, `codedeploy:GetDeploymentConfig`, and `iam:PassRole` for the CodeDeploy service role only.

**First rollout of progressive delivery:** the ECS service changes its deployment controller to CodeDeploy, which forces Terraform to replace the service. Run that apply in a maintenance window, expect a brief interruption, and check the ALB target health afterwards.

The AWS role trust policy must restrict `token.actions.githubusercontent.com` to this repository and the `production` GitHub environment. Do not use administrator access.

`scripts/run_migration_task.sh` reads its inputs from the environment, so the CI runner needs no Terraform state. To run it by hand, export the same values from the Terraform outputs.

Pinned RDS CA bundle: the Dockerfile verifies `global-bundle.pem` against a SHA-256 checksum. When AWS publishes a new bundle, update the checksum in the Dockerfile in the same change.

Dependency locks: edit `requirements.txt` or `requirements-dev.txt`, then run `make lock` and commit the `.lock` files. Builds install only from the hash-pinned locks.

### 6. Identity and first administrator

- Create the initial Cognito administrator through a controlled operator process and add the user to the `Admins` group.
- Provision learner records through the Admin API with their Cognito `sub` as the learner `id`.
- Learners can only enroll/drop their own record; IDs must match their Cognito `sub`.
- Configure DNS to the ALB and verify HTTPS, health checks, Cognito token validation and admin authorization.

## Reliability objectives and operational practice

Suggested starting objectives (validate with product owners before adoption):
- Availability: 99.9% monthly for authenticated API requests, excluding planned maintenance.
- Latency: p95 < 300 ms for reads and p95 < 500 ms for enrollment writes under the agreed normal load.
- Correctness: zero registrations above capacity; zero duplicate `(offering, learner)` registrations; FIFO promotion among eligible waiters.
- Recovery: establish and test a business-approved RPO/RTO; do not assume the defaults meet it.

Operational procedures are in `RUNBOOK.md`; security controls are in `SECURITY.md` and proposed SLOs are in `SLO.md`. First responses for common incidents:
- Elevated 5xx / latency: inspect ALB target health, ECS deployments, application logs, DB connections and recent releases.
- DB saturation: inspect CPU, connections, locks and slow queries; scale RDS or adjust connection pools only after diagnosis.
- Failed deployment: stop rollout, restore prior task definition/image, then validate health and enrollment invariants.
- Data recovery: restore to a separate RDS instance, validate counts/invariants, obtain approval, then execute cutover.
- Security incident: revoke Cognito sessions/credentials as appropriate, preserve CloudTrail/WAF/application logs, rotate secrets and follow incident response policy.

## Repository map

- `app/` — API, authentication, database session, persistence models and transactional domain service.
- `migrations/` — Alembic migrations.
- `tests/` — API smoke tests and PostgreSQL concurrency integration test.
- `terraform/` — AWS infrastructure and remote-state configuration example.
- `scripts/migrate.py` — one-off privileged DB role bootstrap and Alembic migration task.
- `SECURITY.md`, `RUNBOOK.md`, `SLO.md` — security, operations and reliability documentation.
- `SERVICE_CATALOG.md`, `CHANGE_MANAGEMENT.md`, `INCIDENT_RESPONSE.md`, `POSTMORTEM_TEMPLATE.md`, `DR_DRILL.md`, `OPERATIONS_READINESS_CHECKLIST.md`, `ACCESS_REVIEW.md` — operational governance and resilience evidence.
- `GOVERNANCE_SRE_ROADMAP.md` — planned (not yet implemented) governance and SRE steps for this demo project.
- `tests/load/api_read_load.js` — k6 staging read-load profile.
- `.github/workflows/` — CI and ECS deployment.
- `Dockerfile`, `docker-compose.yml` — container build and local stack.
