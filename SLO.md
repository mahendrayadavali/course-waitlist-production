# Service level objectives and error-budget policy

These are candidate targets for business-owner approval. They are not measured guarantees until the service is deployed and the SLIs are verified.

## Service level indicators

| SLI | Initial objective | Measurement / source |
|---|---:|---|
| API availability | 99.9% monthly | 1 − target 5xx responses / ALB requests; CloudWatch `AWS/ApplicationELB` |
| Read latency | p95 < 300 ms | Offering snapshot route; OpenTelemetry HTTP duration |
| Enrollment/drop latency | p95 < 500 ms | Enrollment/drop route; OpenTelemetry HTTP duration |
| Enrollment correctness | 100% | PostgreSQL invariant checks and concurrency suite |
| Capacity violations | 0 | Enrolled count must never exceed offering capacity |
| Duplicate registrations | 0 | Unique DB constraint and integrity audit |
| Recovery point objective | ≤ 15 minutes proposed | Point-in-time restore exercise |
| Recovery time objective | ≤ 60 minutes proposed | Restore/failover exercise |

The 99.9% availability objective allows approximately 43.8 minutes of unavailability in a 30.4-day month. The business owner must approve the eligible request definition and planned-maintenance treatment.

## Error-budget tracking

The budget is computed hourly by a scheduled ECS task (`scripts/error_budget.py`) from ALB request and target-5xx counts over a rolling 30-day window, and published as `ErrorBudgetConsumedPercent`. Alarms fire at 75% (SRE review) and 100% (freeze). CodeDeploy also stops and rolls back a deployment when the fast-burn alarm fires. Automated checks cover the policy; release owners must still read the current budget before approving a release.

## Error-budget policy

- Error budget is 0.1% of eligible requests per calendar month.
- At 50% budget consumption: review reliability trends and risky change volume.
- At 75%: require SRE review and explicit mitigation for high-risk releases.
- At 100%: freeze non-emergency production changes until the SRE owner approves a recovery plan.
- Security fixes and changes required to restore service are not blocked by a release freeze.

## Alert strategy

Terraform provisions CloudWatch metric-math alerts using ALB request count and target 5xx count:
- **Fast burn:** target 5xx ratio > 1% over consecutive five-minute periods.
- **Slow burn:** target 5xx ratio > 0.1% over consecutive one-hour periods.
- Additional pages/tickets: no healthy targets, elevated p95 target latency, high ECS CPU/memory, RDS CPU/connections/free storage and RDS failover/backup events.

Correctness invariants (over-capacity, duplicate registrations, eligible waiter with a free seat) are checked every five minutes by a scheduled ECS task and alarm independently.

The SNS topic is created by Terraform. Set `alarm_email` to a monitored distribution address and confirm the SNS subscription. An unconfirmed subscription is not an operational alert route.

## Telemetry

- Structured JSON logs include request ID, trace ID, span ID, route template, status and duration; avoid student PII and secrets.
- OpenTelemetry instruments FastAPI and SQLAlchemy and exports traces/metrics over OTLP to the ECS ADOT sidecar.
- The ADOT ECS default configuration exports traces to AWS X-Ray and application metrics as CloudWatch EMF in `ECS/AWSOTel/Application`.
- CloudWatch dashboard: `${project}-${environment}-operations`.
- Prometheus `/metrics` remains an authenticated diagnostic endpoint; it is not the primary CloudWatch alert source.

## Governance

The service owner approves the SLO and error-budget policy. The SRE owner owns alert quality, dashboards, operational readiness and quarterly reliability reviews. See `SERVICE_CATALOG.md`, `CHANGE_MANAGEMENT.md`, `INCIDENT_RESPONSE.md`, `DR_DRILL.md` and `OPERATIONS_READINESS_CHECKLIST.md`.
