# Disaster recovery and resilience exercise plan

## Objectives
The following are proposed targets pending business-owner approval:
- RPO: 15 minutes.
- RTO: 60 minutes.
- Availability: 99.9% monthly for eligible API requests.
- Data correctness: no duplicate registrations and no offering over capacity after recovery.

These objectives are not achieved until evidenced by a successful exercise.

## Quarterly exercise schedule
| Quarter | Exercise | Success evidence |
|---|---|---|
| Q1 | RDS point-in-time restore to isolated instance | Restore duration, data loss window, schema and invariant checks |
| Q2 | ECS task/AZ interruption and service recovery | Healthy targets restored, no manual state repair |
| Q3 | Failed release and deployment rollback | Prior immutable task definition/image restored and smoke tests pass |
| Q4 | Regional recovery tabletop and restore decision | Roles, dependencies, runbooks and RPO/RTO gaps recorded |

## RDS restore exercise
1. Change ticket and exercise window approved by service owner.
2. Record restore point and expected data loss window.
3. Restore to a separate isolated RDS instance; do not overwrite production.
4. Run Alembic version check, row-count reconciliation, foreign-key checks and enrollment invariants.
5. Run API smoke and PostgreSQL concurrency tests against the restored instance.
6. Record start/end timestamps, achieved RPO/RTO, issues and evidence.
7. Obtain data-owner approval before any production cutover; exercise normally ends without cutover.

## AZ/task failure exercise
1. Notify stakeholders and confirm on-call coverage.
2. Terminate one non-production ECS task or use an approved fault-injection method.
3. Verify ALB target health, replacement task startup, readiness and user-facing SLI.
4. Verify database reconnection and no duplicate or over-capacity registrations.
5. Record recovery time and alert quality.

## Release rollback exercise
1. Deploy a known-good baseline.
2. Deploy a deliberately unhealthy test revision in non-production.
3. Verify ECS deployment circuit breaker behavior and alarm notifications.
4. Confirm prior task definition is stable and all business-flow smoke tests pass.
5. Record recovery time and operator actions.

## Evidence register
Store approved exercise records in the organization's controlled evidence repository with:
- change/incident ID, date, environment, participants and approver;
- test scenario and expected result;
- metric/dashboard screenshots and CloudWatch log/trace links;
- measured RPO/RTO, recovery timeline and data-integrity results;
- defects, owners and due dates.

## Live failure injection (chaos drill)

The CI suite injects faults in-process (`tests/test_chaos.py`: database outage, commit failure mid-enrollment, client retry after a transient failure). Live drills test the real platform. Run them only in a non-production environment or a scheduled game day with the incident commander present.

Safety guards in `scripts/chaos_drill.py` (all required):
1. `ALLOW_CHAOS=true` in the operator's shell.
2. `--environment <env>` with `--service` ending in `-<env>`.
3. `--confirm CHAOS-<env>` typed exactly.
4. `--execute`; without it the script only prints the plan.

Example, non-production game day:

```powershell
$env:ALLOW_CHAOS = "true"
python -m scripts.chaos_drill --cluster course-waitlist-staging --service course-waitlist-staging `
  --environment staging --confirm CHAOS-staging --base-url https://api.staging.example.com `
  --rds-instance course-waitlist-staging --execute
```

Experiments:
- **Stop one API task** (default): the service must return to its desired count with healthy targets and a passing `/health/ready` within the timeout. The report gives `seconds_to_recover`.
- **Force RDS Multi-AZ failover** (`--rds-instance`): the API must return 503 with a clean error during failover, not hang or corrupt data, and recover once the database is reachable. Run the invariant job afterwards: `python -m scripts.check_invariants` must report zero violations.

Record each drill (date, environment, report JSON, alarms that fired, and any follow-up) in the evidence register. Failed drills are incidents to review, not reasons to skip the next drill.
