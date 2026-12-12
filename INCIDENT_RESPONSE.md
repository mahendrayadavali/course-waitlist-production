# Incident response policy

## Severity model
| Severity | Definition | Initial response target* |
|---|---|---:|
| SEV1 | Broad outage, data integrity/security incident, or critical business process unavailable | 15 minutes |
| SEV2 | Major degradation or key workflow unavailable with limited workaround | 30 minutes |
| SEV3 | Partial degradation with workaround | 1 business day |
| SEV4 | Minor defect or non-urgent operational issue | 5 business days |

*Targets are proposals. The service owner must approve them against staffed support coverage; do not promise 24x7 response without an on-call rota.

## Roles
- Incident commander (IC): owns coordination, severity, decisions and status cadence.
- Operations lead: investigates and executes mitigations.
- Communications lead: stakeholder/customer updates.
- Scribe: maintains timeline, actions, decisions and evidence.
- Security/privacy lead: joins for suspected compromise or personal-data exposure.

## Response lifecycle
1. Detect and acknowledge; create an incident record and assign an IC.
2. Declare severity and assemble the required roles.
3. Establish impact, start time, affected users, data integrity and current risk.
4. Mitigate first: rollback, scale, fail over or disable the affected feature using an approved runbook.
5. Communicate at a cadence appropriate to severity.
6. Verify recovery through user-facing SLIs, health checks and business-flow tests.
7. Preserve evidence and close the incident only after the IC confirms stability.
8. Publish a blameless post-incident review and track corrective actions to closure.

## Communication cadence
- SEV1: every 30 minutes or on material change.
- SEV2: hourly or on material change.
- SEV3/4: at agreed stakeholder checkpoints.

## Security incidents
Preserve CloudTrail, WAF, Cognito, ECS, RDS and application evidence. Follow organizational privacy/breach notification policy. Do not put secrets or learner personal data in public issue trackers or chat channels.
