# Service catalog and ownership

This file is the authoritative service ownership record. This is a single-maintainer assessment project, so roles that need a real organisation are marked **Not assigned** rather than filled with invented names. The service is not production-ready until every Not assigned field names a real person or team alias with a tested contact path.

| Field | Required value |
|---|---|
| Service | Course Waitlist API |
| Business capability | Course offering registration and FIFO waitlist |
| Technical owner | @mahendrayadavali (sole maintainer) |
| Business owner | Not assigned — needs a product/service owner |
| SRE/on-call | Not assigned — needs a staffed rota and escalation policy |
| Security contact | @mahendrayadavali until a security operations contact exists; report privately through GitHub security advisories, not public issues |
| Data owner | Not assigned — needs a learner data steward |
| AWS account / region | Not deployed; Terraform defaults to `ap-south-1` |
| Production URL | Not deployed |
| Criticality | Proposed Tier 2; business owner to approve |
| Support hours | Not assigned — proposed business hours for Tier 2 |
| RPO / RTO | Proposed RPO 15 minutes / RTO 60 minutes; validate by restore exercise |
| SLO | 99.9% monthly API availability proposal |
| Alert channel | SNS topic created by Terraform; subscription owner confirms endpoint |
| Runbook | `RUNBOOK.md` |
| Architecture | `DESIGN.md` |

## Required ownership actions
1. Assign a primary and secondary service owner.
2. Assign a business owner and data steward.
3. Establish a staffed on-call rota appropriate to the approved criticality.
4. Test primary/secondary escalation and incident bridge access.
5. Review ownership and contacts quarterly and after team changes.
6. Record support vendor and AWS support-plan escalation details in the internal CMDB.
