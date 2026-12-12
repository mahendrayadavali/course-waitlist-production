# Security policy and controls

## Security boundaries
- Authentication is delegated to Cognito; API tokens must be RS256-signed access tokens from the configured issuer and client.
- Admin-only actions are offering creation, learner transcript administration and metrics scraping.
- Learner enrollment/drop authorization requires the learner ID to equal the Cognito `sub`, unless the caller is an Admin.
- The ECS execution role injects only the dedicated application DB username/password into the API container from Secrets Manager; the application task role cannot read Secrets Manager. The separate migration task role can read the RDS master and application secrets. Do not grant the API task role access to either secret.
- RDS is private and accepts PostgreSQL only from the application security group.
- ALB terminates TLS; HTTP redirects to HTTPS. WAF applies AWS managed common rules and a rate-based rule.
- Containers run as a non-root user; ECR tags are immutable and image scan-on-push is enabled.
- Logs avoid raw URL paths and learner IDs; request IDs are returned in `x-request-id`.
- Offering snapshots show the full roster (learner IDs) only to Admins. Other learners see seat counts, the waitlist count and their own status and position.
- Containers run with a read-only root filesystem; uvicorn trusts `X-Forwarded-*` headers only from the VPC CIDR.
- The Dockerfile verifies the RDS CA bundle checksum and installs only hash-pinned dependencies.
- Every CI build is scanned with Trivy; a fixable HIGH or CRITICAL finding fails the pipeline. Deployments use the scanned image.
- The WAF runs Known Bad Inputs (including Log4j) and rate limiting in block mode; the Anonymous IP list runs in count mode until false positives are reviewed. Logs are written to CloudWatch with the `authorization` and `cookie` headers redacted.
- Terraform is checked with `fmt`, `validate` and checkov in CI. Each checkov suppression is recorded inline with its justification.

## Required controls before production
- Cognito MFA is enforced by the pool; restrict Admin group membership and periodically review administrator access.
- Configure GitHub OIDC trust to the exact repository and `production` environment.
- Store Terraform state in a dedicated encrypted, versioned S3 bucket with access logging, public access blocked, and state locking.
- Use a separate DB migration/DBA identity. The application must not use the RDS master login.
- Configure AWS CloudTrail organization trail, GuardDuty, Security Hub and Config according to the organization's baseline.
- Define data classification, retention/deletion, access review and breach-response requirements for learner records.
- Review WAF false positives and rate limits before enforcing in production.
- Run SAST, dependency audit, container vulnerability scanning, secret scanning and penetration testing before go-live.
- Pin GitHub Actions to verified commit SHAs for high-assurance supply-chain requirements.

## Reporting
Do not file secrets or production personal data in public issues. Follow the organization's private vulnerability disclosure process.

## Telemetry privacy and access
- OpenTelemetry span attributes must use route templates and opaque offering identifiers only; never attach learner IDs, email addresses, names, transcripts, bearer tokens, request bodies or DB parameters. HTTP span URL/path attributes are overwritten with route templates to avoid recording learner IDs embedded in path parameters.
- Trace sampling is configurable with `OTEL_TRACE_SAMPLE_RATIO` (baseline 10%). Review sampling and retention against privacy and incident-response requirements.
- Restrict CloudWatch log groups, X-Ray traces, dashboards and SNS topics to authorized operations/security roles.
- Keep the ADOT collector image pinned to an approved immutable digest for production and review its release/security notices.
- Test that trace/log correlation does not expose credentials or student records.
