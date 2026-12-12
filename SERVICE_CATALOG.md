# Service catalog and ownership

This file is the authoritative service ownership record. The service is not production-ready until all `TBD` fields are replaced with named people or approved team aliases and tested contact paths.

| Field | Required value |
|---|---|
| Service | Course Waitlist API |
| Business capability | Course offering registration and FIFO waitlist |
| Technical owner | TBD — named team and primary contact |
| Business owner | TBD — product/service owner |
| SRE/on-call | TBD — rota and escalation policy |
| Security contact | TBD — security operations |
| Data owner | TBD — learner data steward |
| AWS account / region | TBD — account ID recorded in approved CMDB, region |
| Production URL | TBD — DNS name |
| Criticality | Proposed Tier 2; business owner to approve |
| Support hours | TBD — 24x7 or business-hours coverage |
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
