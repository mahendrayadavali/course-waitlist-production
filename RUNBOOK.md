# Operations runbook

## Service health and observability
- Liveness: `/health/live` — process is running.
- Readiness: `/health/ready` — database connection is usable.
- Admin metrics: `/metrics` — authenticated diagnostic metrics endpoint.
- Logs: CloudWatch log group `/ecs/<project>-<environment>`, stream prefix `api`.
- Traces: AWS X-Ray / CloudWatch Transaction Search; search using trace ID from structured logs.
- Dashboard: `<project>-<environment>-operations` in CloudWatch.
- Alerts: SNS topic `<project>-<environment>-operations-alerts`; verify subscription confirmation and delivery.
- ECS desired count: at least two tasks in production; autoscaling uses CPU and ALB requests per target.
- RDS: Multi-AZ, encrypted storage, 14-day automated backups, Performance Insights and DB event notifications.

## First five minutes of an alert
1. Acknowledge the alert and create an incident record if user impact is suspected.
2. Identify the alarm, time window, affected environment and current deployment revision.
3. Open the CloudWatch operations dashboard; check healthy targets, ALB request/5xx/latency, ECS CPU/memory and RDS metrics.
4. Search structured logs using `x-request-id`; follow `trace_id` into X-Ray for API-to-database latency.
5. Assign incident commander for SEV1/SEV2 and follow `INCIDENT_RESPONSE.md`.

## SLO fast/slow burn
1. Check target 5xx ratio and request volume; low traffic can make ratios noisy.
2. Compare ALB target 5xx with application logs and traces.
3. Check whether failures correlate with a deployment, database saturation, task restarts or dependency outage.
4. If deployment-correlated, stop rollout and restore the previous immutable task definition/image.
5. If the error budget is exhausted, apply the release-freeze policy in `SLO.md` except for emergency remediation.

## Elevated 5xx or latency
1. Check ALB target health and ECS deployment events.
2. Check CloudWatch application and ADOT collector logs.
3. Compare ALB 5xx, target 5xx, p95 target response time, ECS CPU/memory and RDS CPU/connections/latency.
4. Use trace spans to identify whether time is spent in API handling or PostgreSQL.
5. If database saturation is present, check long-running transactions and locks before changing pool sizes or instance class.
6. Verify recovery using synthetic smoke checks and enrollment business-flow tests.

## No healthy ALB targets
1. Check ECS service events, task stop reasons, container health checks and image pull failures.
2. Check both API and ADOT collector container health; collector is essential to the task.
3. Verify the application can reach RDS and Secrets Manager through the configured network paths.
4. Confirm `/health/ready` is returning 200 and the target group health check path matches.
5. Do not reduce desired count below two in production to silence a deployment issue.

## Database failover or outage
1. Check RDS events, Multi-AZ failover events, CloudWatch metrics and Performance Insights.
2. Verify ECS tasks reconnect; SQLAlchemy `pool_pre_ping` checks stale pooled connections.
3. Do not restart all tasks repeatedly during an RDS failover.
4. If unavailable beyond the approved SLO, invoke incident commander and stakeholder communications.
5. If recovery exceeds RTO, follow `DR_DRILL.md` and approved recovery decision tree.

## Failed release
1. Stop subsequent deployment runs. The deploy workflow rolls back automatically if the smoke test or optional load check fails; check whether that rollback ran.
2. Restore previous task definition/image (`PREVIOUS_TASK_DEFINITION` in the workflow log) if it did not.
3. Wait for ECS stability and ALB healthy targets.
4. Run `scripts/post_deploy_smoke.sh` and verify enrollment/waitlist invariants.
5. Preserve failed task definition, commit SHA, trace IDs and logs for post-incident review.

## Enrollment/capacity incident

Alarm `<project>-<environment>-enrollment-invariant-violation` fires when the scheduled check (every five minutes, same image, `python -m scripts.check_invariants`) finds over-capacity, duplicate, or eligible-waiter-with-free-seat data. Alarm `<project>-<environment>-invariant-job-not-running` fires if the check has not reported for 15 minutes; investigate the scheduled ECS task before trusting the absence of violations.

Find the offending rows in the `invariant_violation` JSON log events; each names the `check` and `offering_id`.
1. Stop further deployments and preserve request IDs, trace IDs and database logs.
2. Query registration counts grouped by offering/status.
3. Confirm `ENROLLED` count never exceeds offering capacity and `(offering_id, learner_id)` remains unique.
4. Inspect waitlist order by `created_at, id`; promotion skips but retains ineligible learners.
5. Do not manually change registration status without an approved transaction and audit record.
6. If invariant breach is confirmed, freeze writes and execute an approved repair plan.

## Recovery
- Restore RDS point-in-time to a separate instance.
- Validate schema version, row counts, unique constraints and enrollment invariants.
- Obtain data-owner approval before endpoint/DNS cutover.
- Record achieved RPO/RTO; update recovery procedures after each exercise.
- Store evidence in the approved evidence repository; see `DR_DRILL.md`.

## Kill switch: enrollment writes

`FEATURE_FLAGS=enrollment_writes=off` makes enroll and drop return 503 while reads continue. Use it when enrollment itself is causing an incident (for example data corruption suspected or a runaway client). Changing the value means registering a new task-definition revision with the variable set and rolling it out through the normal deploy path. Turn it back on as soon as the cause is contained, then run `python -m scripts.check_invariants`. Record the switch and the time it was turned off and on in the incident record.

## Error budget

The hourly `error-budget` scheduled task writes `ErrorBudgetConsumedPercent` (30-day rolling) to the `course-waitlist/SLO` namespace. Alarms:
- At 75%: `<project>-<environment>-error-budget-75-percent`. Follow the SRE review steps in `SLO.md` before high-risk releases.
- At 100%: `<project>-<environment>-error-budget-exhausted`. Non-emergency production changes are frozen. The deploy workflow itself does not enforce the freeze, so the release owner must check this alarm before approving a release.

To see the numbers by hand: `python -m scripts.error_budget --load-balancer <arn-suffix>`.

## Progressive delivery (CodeDeploy)

Each deployment shifts 10% of traffic to the new task set, waits five minutes, then cuts over. CodeDeploy rolls back automatically if the ALB 5xx alarm or the fast error-budget burn alarm fires. Watch a deployment with `aws deploy get-deployment --deployment-id <id>`. A manual rollback is a new deployment of the previous revision with `CodeDeployDefault.ECSAllAtOnce`; the deploy workflow does this automatically after a failed post-deploy check.

## DORA metrics

Each production deploy attempt uploads a `deployment-record-<run_id>` artifact. Download the artifacts for a window into a folder (for example with `gh run download` or the GitHub API) and run `python -m scripts.dora --records-dir <folder> --window-days 30`. The output gives deployment frequency, median lead time, change-failure rate and median time to restore.
