# Architecture and domain design

## Service boundary
The service manages course offerings, learners, completed-course prerequisites, registrations and waitlist promotion. A registration has one of two states: `ENROLLED` or `WAITLISTED`.

## Domain invariants
1. Enrolled registrations for an offering never exceed its capacity.
2. `(offering_id, learner_id)` is unique.
3. A learner cannot be both enrolled and waitlisted for the same offering.
4. Waitlist order is FIFO by registration ID. IDs are assigned while the offering row is locked, so they follow arrival order across ECS tasks; `created_at` comes from each task's clock and is kept for auditing only.
5. Promotion scans from the front and selects the first eligible learner.
6. An ineligible learner encountered during promotion is skipped but retained in their original queue position.
7. An already-enrolled learner is not evicted if their transcript later changes.
8. Ineligible learners cannot join a waitlist at request time.
9. Dropping a waitlisted learner removes only that registration; dropping an enrolled learner triggers promotion.

## Transaction and concurrency model
All write operations for an offering first lock its `offerings` row with PostgreSQL `SELECT ... FOR UPDATE`. Capacity checks, registration state changes and promotion occur in the same transaction. This serializes competing writes for one offering across multiple ECS tasks/processes. A database unique constraint is a second line of defense against duplicate registrations.

Transcript updates lock offerings in deterministic ID order and run promotion within the same transaction. This is intentionally conservative and can become a throughput bottleneck if a learner transcript update must scan many offerings. For larger catalogs, maintain a learner-to-offering prerequisite index or publish transcript-change events into a durable work queue while preserving transactional correctness.

Read operations do not take offering locks. Snapshot output is an observational view, not a transaction token for subsequent writes.

## Persistence
- `offerings`: capacity and JSON prerequisite list.
- `learners`: JSON list of completed course codes.
- `registrations`: one row per offering/learner, with state and queue timestamp.
- Foreign keys protect referential integrity.
- Alembic owns schema evolution; application startup does not mutate schema.

## Authentication and authorization
Cognito access tokens are verified using the pool JWKS, issuer, token type and app-client ID. The API does not accept ID tokens. Cognito group `Admins` controls offering/learner administration and metrics. Learner self-service uses Cognito `sub` as the learner ID. Do not use email addresses as primary learner identifiers.

## Infrastructure decisions
- ECS Fargate over EKS: the workload is a small stateless API and does not justify operating a Kubernetes control plane.
- RDS PostgreSQL over in-memory state: state must survive task replacement and multiple replicas.
- ALB + WAF: TLS termination, health checks and edge filtering/rate limiting.
- Cognito: managed identity provider; no home-grown password storage.
- Secrets Manager: the app task role can read only the dedicated application DB secret. A separate migration role can read the RDS-managed admin secret.
- Terraform: infrastructure is reviewed and changed through plans; production state must use remote encrypted/versioned storage and locking.

## Known design limits
- No front-end, payment integration, notification queue, multi-term catalog or course-grade/co-requisite model.
- Idempotency keys are optional. Enroll and drop accept an `Idempotency-Key` header, scoped to the caller's Cognito `sub` and kept for 24 hours. A retry returns the original outcome; reusing a key for a different request returns 422. Expired rows are replaced on reuse; a scheduled purge job is not yet in place.
- Transcript updates currently scan and lock all offerings. Measure before scaling to large catalogs.
- No cross-region active-active deployment. RDS Multi-AZ addresses AZ-level availability, not regional disaster recovery.
- Current metrics include HTTP and business outcome counters. Distributed tracing, notification routing, formal load/chaos testing and production recovery evidence remain go-live work.
