# Governance and SRE roadmap

**Status: planned, not implemented.** This repository is a demonstration setup. The steps below are what this project would do next to raise DevOps governance and SRE maturity. None of them has been carried out here, and no other document in this repository should be read as claiming they have.

## Why these are next

The repository already describes the processes (change management, incident response, access review, DR drills, SLOs). What it cannot show yet is evidence that those processes are enforced and exercised. Each item below turns a written process into something a reviewer can verify.

## Governance

| # | Step | Evidence it produces | Effort |
|---|---|---|---|
| G1 | Protect `main`: require a pull request, passing `quality`, `image` and `terraform` checks, and a CODEOWNERS review; block force-push and deletion | Branch protection settings; every merge shows checks and an approving review | ~10 min |
| G2 | Create a `production` GitHub environment with a required reviewer and self-review disabled; scope `AWS_DEPLOY_ROLE_ARN` to it | Deploy runs pause for named approval | ~10 min |
| G3 | Turn on secret scanning, push protection, Dependabot alerts and private vulnerability reporting | Repository security settings; reporting path for `SECURITY.md` | ~5 min |
| G4 | Process Dependabot PRs through the protected flow instead of leaving them open | Merged PR history showing review and green checks | Ongoing |
| G5 | Write a postmortem for the 2026-12-12 CI incident using `POSTMORTEM_TEMPLATE.md`: the pinned `trivy-action` v0.28.0 depended on a `setup-trivy` tag removed upstream, `main` went red, and the repaired scan found 9 fixable HIGH base-image CVEs (fixed in PR #12) | A real incident record with timeline, root cause and corrective actions | ~1 h |
| G6 | Complete one access review in `ACCESS_REVIEW.md`: repository collaborators, GitHub App installations, Actions secrets and the OIDC deploy role's permissions | Dated, signed review record | ~30 min |
| G7 | Fill the readiness checklist owners once real people hold the roles marked "Not assigned" in `SERVICE_CATALOG.md` | Named owners with tested contact paths | Needs an organisation |

## SRE

Local drills (G-independent) run against Docker Compose and must be labelled **local, not AWS** when recorded in `DR_DRILL.md`.

| # | Step | Evidence it produces | Needs AWS? |
|---|---|---|---|
| S1 | Run `tests/load/api_read_load.js` (k6) against the local stack; compare p95 latency and error rate with the targets in `SLO.md` | Recorded latency/error figures and the error budget consumed | No |
| S2 | Backup and restore drill: `pg_dump`, drop the database, restore, run `scripts/check_invariants.py`, record elapsed time | Local restore time and a zero-violation invariant check | No |
| S3 | Chaos drill: stop PostgreSQL during concurrent enrollments; confirm the API returns 503, recovers when the database returns, and leaves zero invariant violations | Drill log with timings and invariant result | No |
| S4 | Rollback drill: deploy a deliberately failing revision and confirm CodeDeploy rolls back on the 5xx alarm | Deployment record and rollback time | Yes |
| S5 | RDS point-in-time restore and Multi-AZ failover; measure against the proposed RPO 15 min / RTO 60 min | Measured RPO/RTO | Yes |
| S6 | Fire each critical alarm in non-production and confirm SNS delivery is acknowledged | Alarm test log | Yes |
| S7 | Staff an on-call rota and run one paging test | Rota and acknowledged page | Yes, plus people |

## Expected effect

On the rubric in `ENGINEERING_SCORECARD.md`, completing G1–G6 would move Operational governance from about 6 to about 8, and S1–S3 would move SRE / reliability from 7.5 to about 8.5. Reaching 9 or above in either area needs the AWS-backed steps (S4–S7) and real owners (G7).
