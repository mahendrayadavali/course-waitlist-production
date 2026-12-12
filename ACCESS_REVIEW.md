# Quarterly access review record

Complete quarterly and after material team/role changes. Store completed records in the approved evidence repository, not in public GitHub issues.

## Review scope
- AWS IAM roles and trust policies, especially GitHub OIDC deploy and ECS task/migration roles.
- Cognito `Admins` group membership and MFA enrollment.
- GitHub repository admins, branch protection, CODEOWNERS and production environment reviewers.
- Secrets Manager app DB secret access and rotation.
- RDS DBA/migration access and break-glass credentials.
- CloudWatch logs, X-Ray traces, dashboards and SNS subscriptions.
- Third-party support/on-call integrations.

## Review record
| Field | Value |
|---|---|
| Review period | YYYY-QN |
| Reviewer | TBD |
| Approver | TBD |
| Date completed | TBD |
| Evidence link | TBD |

## Findings
| Identity / role | Access | Business justification | Keep / modify / revoke | Owner | Due date |
|---|---|---|---|---|---|

## Attestation
- [ ] Every privileged identity has a current business owner.
- [ ] No departed or inactive users retain access.
- [ ] Production approvers are independent from deployment authors.
- [ ] OIDC trust is restricted to the intended repository/ref/environment.
- [ ] App runtime cannot retrieve RDS master or migration secrets.
- [ ] Break-glass access was reviewed and all use is accounted for.
- [ ] Exceptions have expiry dates and risk acceptance.
