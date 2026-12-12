# Production operational readiness checklist

A production launch is blocked until all critical items are evidenced and signed off.

## Service ownership
- [ ] Named business owner, technical owner, data owner, security contact and SRE primary/secondary.
- [ ] Service catalog completed; tier/criticality and support hours approved.
- [ ] On-call rota and escalation path tested during staffed coverage.
- [ ] SNS subscription confirmed; paging route and backup route tested.

## Observability
- [ ] Structured logs include request ID, trace ID, span ID, route template and response status.
- [ ] PII/secrets are excluded from logs, metrics and trace attributes.
- [ ] OpenTelemetry traces reach AWS X-Ray; DB spans and API spans verified.
- [ ] CloudWatch dashboard reviewed by on-call engineer.
- [ ] Alarms tested with controlled non-production fault injection.
- [ ] Alarm runbooks, owners, severity and notification destinations exist.
- [ ] Retention, sampling, log access and cost budgets approved.

## Reliability / SRE
- [ ] SLOs and eligible request definitions approved by business owner.
- [ ] Error-budget policy and release freeze authority agreed.
- [ ] Capacity/load/soak tests completed at expected peak plus agreed headroom.
- [ ] ECS scale-out/in behavior verified; database connection budget validated.
- [ ] PostgreSQL row-lock concurrency tests pass against PostgreSQL.
- [ ] Backup restore, Multi-AZ failover and ECS task/AZ failure exercises pass.
- [ ] RPO/RTO measured and accepted.
- [ ] Rollback and forward-fix procedures tested.
- [ ] No known critical data-integrity defect or unresolved critical/high security issue.

## Operational governance
- [ ] Protected main branch, CODEOWNERS and required CI checks enabled.
- [ ] Production environment has independent required reviewers and self-review disabled.
- [ ] Change record, risk, implementation, validation and rollback evidence required.
- [ ] Emergency change and break-glass process approved and audited.
- [ ] Incident roles, severity definitions and communication cadence tested.
- [ ] Blameless postmortem process and corrective-action tracking in place.
- [ ] Quarterly access review, secret rotation review and DR exercises scheduled.
- [ ] Cost owner, budget alerts and resource tagging policy established.

## Go-live approval
| Role | Name | Decision | Date |
|---|---|---|---|
| Business owner | TBD | Pending | |
| Technical owner | TBD | Pending | |
| SRE owner | TBD | Pending | |
| Security owner | TBD | Pending | |
| Data owner | TBD | Pending | |

A checked box requires a link to evidence in the controlled evidence repository. Verbal confirmation is insufficient for critical controls.
