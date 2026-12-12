#!/usr/bin/env bash
# Runs the one-off migration task and fails unless it exits 0.
# Inputs come from the environment (the deploy workflow sets them from GitHub variables), so no
# Terraform state or backend is needed on the CI runner.
set -euo pipefail

: "${ECS_CLUSTER:?Set ECS_CLUSTER}"
: "${MIGRATION_TASK_DEFINITION:?Set MIGRATION_TASK_DEFINITION to the revision ARN to run}"
: "${MIGRATION_SUBNETS:?Set MIGRATION_SUBNETS to a comma-separated list of private subnet IDs}"
: "${MIGRATION_SECURITY_GROUP:?Set MIGRATION_SECURITY_GROUP to the application security group ID}"

TASK_ARN="$(aws ecs run-task \
  --cluster "$ECS_CLUSTER" \
  --task-definition "$MIGRATION_TASK_DEFINITION" \
  --launch-type FARGATE \
  --network-configuration "awsvpcConfiguration={subnets=[$MIGRATION_SUBNETS],securityGroups=[$MIGRATION_SECURITY_GROUP],assignPublicIp=DISABLED}" \
  --query 'tasks[0].taskArn' --output text)"

if [[ -z "$TASK_ARN" || "$TASK_ARN" == "None" ]]; then
  echo "Failed to start migration task" >&2
  exit 1
fi

aws ecs wait tasks-stopped --cluster "$ECS_CLUSTER" --tasks "$TASK_ARN"
EXIT_CODE="$(aws ecs describe-tasks --cluster "$ECS_CLUSTER" --tasks "$TASK_ARN" \
  --query "tasks[0].containers[?name=='migration'].exitCode | [0]" --output text)"

if [[ "$EXIT_CODE" != "0" ]]; then
  echo "Migration task failed (exit code: $EXIT_CODE). Inspect CloudWatch logs." >&2
  exit 1
fi

echo "Migration task completed successfully: $TASK_ARN"
