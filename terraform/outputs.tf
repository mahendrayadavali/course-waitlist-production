output "api_load_balancer_dns" {
  value = aws_lb.app.dns_name
}
output "ecr_repository_url" {
  value = aws_ecr_repository.app.repository_url
}
output "rds_endpoint" {
  value = aws_db_instance.db.address
}
output "ecs_cluster_name" {
  value = aws_ecs_cluster.app.name
}
output "ecs_service_name" {
  value = aws_ecs_service.app.name
}
output "cognito_user_pool_id" {
  value = aws_cognito_user_pool.users.id
}
output "cognito_client_id" {
  value = aws_cognito_user_pool_client.api.id
}
output "cognito_issuer" {
  value = "https://cognito-idp.${var.aws_region}.amazonaws.com/${aws_cognito_user_pool.users.id}"
}

output "rds_master_secret_arn" {
  value     = aws_db_instance.db.master_user_secret[0].secret_arn
  sensitive = true
}

output "migration_task_definition_arn" {
  value = aws_ecs_task_definition.migration.arn
}
output "private_subnet_ids" {
  value = module.vpc.private_subnets
}
output "app_security_group_id" {
  value = aws_security_group.app.id
}

output "operations_dashboard_name" {
  value = aws_cloudwatch_dashboard.operations.dashboard_name
}
output "operations_alert_topic_arn" {
  value = aws_sns_topic.operations.arn
}

output "operations_dashboard_url" {
  value = "https://${var.aws_region}.console.aws.amazon.com/cloudwatch/home?region=${var.aws_region}#dashboards:name=${aws_cloudwatch_dashboard.operations.dashboard_name}"
}

output "codedeploy_application" {
  value = aws_codedeploy_app.app.name
}
output "codedeploy_deployment_group" {
  value = aws_codedeploy_deployment_group.app.deployment_group_name
}
