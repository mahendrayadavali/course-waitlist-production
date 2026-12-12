# Change management and release governance

## Change classes
- **Standard:** pre-approved, repeatable, low-risk changes covered by an established runbook.
- **Normal:** application, infrastructure, IAM, database or configuration changes requiring peer review and a deployment plan.
- **Emergency:** changes needed to restore service or address an active security/reliability risk; retrospective review is mandatory.

## Required controls for normal production changes
1. Work item identifies business purpose, owner and risk.
2. Pull request receives at least one qualified peer approval; CODEOWNERS approval is required for protected paths.
3. CI passes tests, lint/type checks, dependency audit, security scan, image build and Terraform validation.
4. SLO/error-budget impact and current incident state are reviewed.
5. Database changes follow expand/migrate/contract and have a tested rollback or forward-fix plan.
6. Production deployment uses the protected GitHub `production` environment with required reviewers and restricted branch/tag rules.
7. Deployment is tied to an immutable commit SHA and image digest; deployment record includes task definition revision.
8. Post-deploy smoke tests verify readiness and liveness; business-flow verification is required for releases affecting enrollment.
9. Change owner monitors the service for an agreed observation window and closes the work item with evidence.

## Emergency changes
- Incident commander or delegated change authority approves the change.
- Keep the patch minimal and reversible.
- Preserve logs, approvals, commit SHA and deployment evidence.
- Complete a retrospective change review within two business days.

## Separation of duties
- Developers cannot approve their own production change.
- Production approvers must be independent of the change author.
- IAM, secret, network and database-admin changes require the relevant platform/security owner.
- Break-glass access is time-bound, logged, MFA-protected and reviewed after use.

## Required GitHub repository settings
- Protect `main`; require pull requests, CODEOWNERS, status checks and no force pushes.
- Require signed commits if supported by organizational policy.
- Protect the `production` environment with required reviewers and prevent self-review.
- Restrict deployment to `main` and approved release workflows.
- Use OIDC role trust scoped to repository, branch and environment.
- Set repository variable `API_BASE_URL` to the deployed HTTPS URL to enable the post-deployment health smoke test.
