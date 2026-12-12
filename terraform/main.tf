data "aws_caller_identity" "current" {}

module "vpc" {
  # checkov:skip=CKV_TF_1:Registry module pinned to an exact released version; commit-hash pinning applies to git sources.
  source               = "terraform-aws-modules/vpc/aws"
  version              = "6.9.0"
  name                 = "${var.project}-${var.environment}"
  cidr                 = local.vpc_cidr
  azs                  = var.availability_zones
  private_subnets      = ["10.40.1.0/24", "10.40.2.0/24"]
  public_subnets       = ["10.40.101.0/24", "10.40.102.0/24"]
  database_subnets     = ["10.40.11.0/24", "10.40.12.0/24"]
  enable_nat_gateway   = true
  single_nat_gateway   = var.environment != "prod"
  enable_dns_hostnames = true
  enable_dns_support   = true
  tags                 = local.tags
}

locals {
  vpc_cidr              = "10.40.0.0/16"
  private_subnet_cidrs  = ["10.40.1.0/24", "10.40.2.0/24"]
  database_subnet_cidrs = ["10.40.11.0/24", "10.40.12.0/24"]
  name                  = "${var.project}-${var.environment}"
  tags                  = { Project = var.project, Environment = var.environment, ManagedBy = "Terraform" }
}

resource "aws_security_group" "alb" {
  name        = "${local.name}-alb"
  description = "Public ALB: HTTPS in, HTTP only to redirect, traffic to app tasks on 8080"
  vpc_id      = module.vpc.vpc_id
  ingress {
    description = "HTTP (redirects to HTTPS)"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    # checkov:skip=CKV_AWS_260:Port 80 is only used to issue the 301 redirect to HTTPS.
    cidr_blocks = ["0.0.0.0/0"]
  }
  ingress {
    description = "HTTPS from clients"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  egress {
    description = "Health checks and forwarding to app tasks"
    from_port   = 8080
    to_port     = 8080
    protocol    = "tcp"
    cidr_blocks = local.private_subnet_cidrs
  }
  tags = local.tags
}
resource "aws_security_group" "app" {
  name        = "${local.name}-app"
  description = "ECS API tasks: 8080 from ALB; egress to HTTPS APIs (Secrets Manager, Cognito, ECR) and PostgreSQL"
  vpc_id      = module.vpc.vpc_id
  ingress {
    description     = "HTTP from the ALB"
    from_port       = 8080
    to_port         = 8080
    protocol        = "tcp"
    security_groups = [aws_security_group.alb.id]
  }
  egress {
    description = "HTTPS to AWS APIs through NAT"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  egress {
    description = "PostgreSQL to RDS in the database subnets"
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = local.database_subnet_cidrs
  }
  tags = local.tags
}
resource "aws_security_group" "db" {
  name        = "${local.name}-db"
  description = "RDS PostgreSQL: 5432 from application tasks only; no outbound rules"
  vpc_id      = module.vpc.vpc_id
  ingress {
    description     = "PostgreSQL from application tasks"
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.app.id]
  }
  tags = local.tags
}

resource "aws_db_parameter_group" "db" {
  name   = "${local.name}-postgres16"
  family = "postgres16"
  parameter {
    name         = "rds.force_ssl"
    value        = "1"
    apply_method = "immediate"
  }
  parameter {
    name         = "log_min_duration_statement"
    value        = "1000"
    apply_method = "immediate"
  }
  tags = local.tags
}

data "aws_iam_policy_document" "kms" {
  statement {
    sid = "EnableRootAccountPermissions"
    # checkov:skip=CKV_AWS_109:Key policies must use resource "*"; this root statement is AWS's default key-administration pattern.
    # checkov:skip=CKV_AWS_111:Key policies must use resource "*"; this root statement is AWS's default key-administration pattern.
    # checkov:skip=CKV_AWS_356:Key policies must use resource "*"; this root statement is AWS's default key-administration pattern.
    actions   = ["kms:*"]
    resources = ["*"]
    principals {
      type        = "AWS"
      identifiers = ["arn:aws:iam::${data.aws_caller_identity.current.account_id}:root"]
    }
  }
  statement {
    sid       = "AllowCloudWatchLogsEncryption"
    actions   = ["kms:Encrypt*", "kms:Decrypt*", "kms:ReEncrypt*", "kms:GenerateDataKey*", "kms:Describe*"]
    resources = ["*"]
    principals {
      type        = "Service"
      identifiers = ["logs.${var.aws_region}.amazonaws.com"]
    }
    condition {
      test     = "ArnLike"
      variable = "kms:EncryptionContext:aws:logs:arn"
      values   = ["arn:aws:logs:${var.aws_region}:${data.aws_caller_identity.current.account_id}:*"]
    }
  }
  statement {
    sid       = "AllowAlarmsAndEventsToPublishToEncryptedTopic"
    actions   = ["kms:Decrypt", "kms:GenerateDataKey*"]
    resources = ["*"]
    principals {
      type        = "Service"
      identifiers = ["cloudwatch.amazonaws.com", "events.amazonaws.com"]
    }
  }
}
resource "aws_kms_key" "data" {
  description         = "${local.name} data encryption (ECR, logs, RDS Performance Insights, SNS)"
  enable_key_rotation = true
  policy              = data.aws_iam_policy_document.kms.json
  tags                = local.tags
}
resource "aws_kms_alias" "data" {
  name          = "alias/${local.name}-data"
  target_key_id = aws_kms_key.data.key_id
}

data "aws_iam_policy_document" "rds_monitoring_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["monitoring.rds.amazonaws.com"]
    }
  }
}
resource "aws_iam_role" "rds_monitoring" {
  name               = "${local.name}-rds-monitoring"
  assume_role_policy = data.aws_iam_policy_document.rds_monitoring_assume.json
  tags               = local.tags
}
resource "aws_iam_role_policy_attachment" "rds_monitoring" {
  role       = aws_iam_role.rds_monitoring.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonRDSEnhancedMonitoringRole"
}

resource "aws_db_instance" "db" {
  identifier                            = local.name
  engine                                = "postgres"
  engine_version                        = "16"
  instance_class                        = var.db_instance_class
  parameter_group_name                  = aws_db_parameter_group.db.name
  storage_type                          = "gp3"
  allocated_storage                     = 30
  max_allocated_storage                 = 100
  db_name                               = "waitlist"
  username                              = "waitlist_admin"
  port                                  = 5432
  db_subnet_group_name                  = module.vpc.database_subnet_group_name
  vpc_security_group_ids                = [aws_security_group.db.id]
  publicly_accessible                   = false
  storage_encrypted                     = true
  kms_key_id                            = aws_kms_key.data.arn
  manage_master_user_password           = true
  backup_retention_period               = 14
  deletion_protection                   = true
  skip_final_snapshot                   = false
  final_snapshot_identifier             = "${local.name}-final"
  multi_az                              = true
  auto_minor_version_upgrade            = true
  copy_tags_to_snapshot                 = true
  iam_database_authentication_enabled   = true
  enabled_cloudwatch_logs_exports       = ["postgresql"]
  monitoring_interval                   = 60
  monitoring_role_arn                   = aws_iam_role.rds_monitoring.arn
  performance_insights_enabled          = true
  performance_insights_retention_period = 7
  performance_insights_kms_key_id       = aws_kms_key.data.arn
  tags                                  = local.tags
}

resource "aws_ecr_repository" "app" {
  name                 = local.name
  image_tag_mutability = "IMMUTABLE"
  image_scanning_configuration { scan_on_push = true }
  encryption_configuration {
    encryption_type = "KMS"
    kms_key         = aws_kms_key.data.arn
  }
  tags = local.tags
}
resource "aws_cloudwatch_log_group" "app" {
  name              = "/ecs/${local.name}"
  retention_in_days = 365
  kms_key_id        = aws_kms_key.data.arn
  tags              = local.tags
}
resource "aws_cloudwatch_log_group" "waf" {
  # WAF logging requires the aws-waf-logs- prefix.
  name              = "aws-waf-logs-${local.name}"
  retention_in_days = 365
  kms_key_id        = aws_kms_key.data.arn
  tags              = local.tags
}
resource "aws_iam_role" "execution" {
  name               = "${local.name}-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
  tags               = local.tags
}
data "aws_iam_policy_document" "ecs_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}
resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}
resource "aws_iam_role_policy" "execution_secrets" {
  name = "${local.name}-execution-secrets"
  role = aws_iam_role.execution.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = var.app_db_secret_arn
      }, {
      Effect   = "Allow"
      Action   = ["kms:Decrypt"]
      Resource = aws_kms_key.data.arn
    }]
  })
}

resource "aws_iam_role" "task" {
  name               = "${local.name}-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
  tags               = local.tags
}


resource "aws_iam_role_policy" "observability" {
  name = "${local.name}-observability"
  role = aws_iam_role.task.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      # X-Ray trace APIs do not support resource-level permissions.
      Sid    = "XRayTracing"
      Effect = "Allow"
      Action = [
        "xray:PutTraceSegments",
        "xray:PutTelemetryRecords",
        "xray:GetSamplingRules",
        "xray:GetSamplingTargets",
        "xray:GetSamplingStatisticSummaries"
      ]
      Resource = "*"
      }, {
      Sid      = "ApplicationLogs"
      Effect   = "Allow"
      Action   = ["logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"]
      Resource = "${aws_cloudwatch_log_group.app.arn}:*"
      }, {
      Sid       = "EmfMetrics"
      Effect    = "Allow"
      Action    = ["cloudwatch:PutMetricData"]
      Resource  = "*"
      Condition = { StringEquals = { "cloudwatch:namespace" = ["ECS/AWSOTel/Application", "${local.name}/Correctness", "course-waitlist/SLO"] } }
      }, {
      # Read-only ALB counts for the error-budget calculation. These APIs do not support resource-level permissions.
      Sid      = "ReadSloMetrics"
      Effect   = "Allow"
      Action   = ["cloudwatch:GetMetricStatistics"]
      Resource = "*"
    }]
  })
}

resource "aws_iam_role" "migration" {
  name               = "${local.name}-migration-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
  tags               = local.tags
}
resource "aws_iam_role_policy" "migration_secrets" {
  name = "${local.name}-migration-secrets"
  role = aws_iam_role.migration.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = ["secretsmanager:GetSecretValue"]
      Resource = [
        aws_db_instance.db.master_user_secret[0].secret_arn,
        var.app_db_secret_arn
      ]
    }]
  })
}
resource "aws_ecs_task_definition" "migration" {
  family                   = "${local.name}-migration"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "256"
  memory                   = "512"
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.migration.arn
  depends_on = [
    aws_iam_role_policy.migration_secrets,
    aws_iam_role_policy_attachment.execution
  ]
  container_definitions = jsonencode([{
    name      = "migration"
    image     = var.container_image
    essential = true
    command   = ["python", "scripts/migrate.py"]
    environment = [
      { name = "DB_HOST", value = aws_db_instance.db.address },
      { name = "DB_NAME", value = "waitlist" },
      { name = "DB_ADMIN_SECRET_ARN", value = aws_db_instance.db.master_user_secret[0].secret_arn },
      { name = "APP_DB_SECRET_ARN", value = var.app_db_secret_arn },
      { name = "AWS_REGION", value = var.aws_region }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.app.name
        awslogs-region        = var.aws_region
        awslogs-stream-prefix = "migration"
      }
    }
  }])
  tags = local.tags
}

resource "aws_s3_bucket" "alb_logs" {
  # checkov:skip=CKV_AWS_145:ELB access logs support only SSE-S3 (AES256); SSE-KMS is not supported for this log source.
  # checkov:skip=CKV_AWS_18:This bucket is the log sink; server access logging of the sink is not needed.
  # checkov:skip=CKV_AWS_144:Access logs are operational and regenerated per request; cross-region replication is not part of the RPO/RTO objective.
  # checkov:skip=CKV2_AWS_62:No consumer reacts to individual log objects; logs are read by operators on demand.
  bucket = "${local.name}-alb-logs-${data.aws_caller_identity.current.account_id}"
  tags   = local.tags
}
resource "aws_s3_bucket_public_access_block" "alb_logs" {
  bucket                  = aws_s3_bucket.alb_logs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_versioning" "alb_logs" {
  bucket = aws_s3_bucket.alb_logs.id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_server_side_encryption_configuration" "alb_logs" {
  bucket = aws_s3_bucket.alb_logs.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}
resource "aws_s3_bucket_lifecycle_configuration" "alb_logs" {
  bucket = aws_s3_bucket.alb_logs.id
  rule {
    id     = "expire-access-logs"
    status = "Enabled"
    filter {}
    expiration { days = 365 }
    abort_incomplete_multipart_upload { days_after_initiation = 1 }
  }
}
data "aws_elb_service_account" "main" {}
data "aws_iam_policy_document" "alb_logs" {
  statement {
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.alb_logs.arn}/alb/*"]
    principals {
      type        = "AWS"
      identifiers = [data.aws_elb_service_account.main.arn]
    }
  }
}
resource "aws_s3_bucket_policy" "alb_logs" {
  bucket = aws_s3_bucket.alb_logs.id
  policy = data.aws_iam_policy_document.alb_logs.json
}

resource "aws_lb" "app" {
  name                       = substr(local.name, 0, 32)
  load_balancer_type         = "application"
  subnets                    = module.vpc.public_subnets
  security_groups            = [aws_security_group.alb.id]
  drop_invalid_header_fields = true
  enable_deletion_protection = true
  access_logs {
    bucket  = aws_s3_bucket.alb_logs.id
    prefix  = "alb"
    enabled = true
  }
  depends_on = [aws_s3_bucket_policy.alb_logs]
  tags       = local.tags
}
resource "aws_lb_target_group" "app" {
  # checkov:skip=CKV_AWS_378:Traffic from the ALB to tasks stays inside the VPC on private subnets; TLS to tasks would need per-task certificate management.
  name        = substr("${local.name}-tg", 0, 32)
  port        = 8080
  protocol    = "HTTP"
  vpc_id      = module.vpc.vpc_id
  target_type = "ip"
  health_check {
    path                = "/health/ready"
    healthy_threshold   = 2
    unhealthy_threshold = 3
    interval            = 30
    matcher             = "200"
  }
  tags = local.tags
}
resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.app.arn
  port              = 80
  protocol          = "HTTP"
  default_action {
    type = "redirect"
    redirect {
      port        = "443"
      protocol    = "HTTPS"
      status_code = "HTTP_301"
    }
  }
}
resource "aws_lb_listener" "https" {
  lifecycle {
    ignore_changes = [default_action]
  }
  load_balancer_arn = aws_lb.app.arn
  port              = 443
  protocol          = "HTTPS"
  certificate_arn   = var.acm_certificate_arn
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app.arn
  }
}


resource "aws_cognito_user_pool" "users" {
  name                     = local.name
  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]
  password_policy {
    minimum_length    = 12
    require_lowercase = true
    require_uppercase = true
    require_numbers   = true
    require_symbols   = true
  }
  mfa_configuration = "ON"
  software_token_mfa_configuration { enabled = true }
  account_recovery_setting {
    recovery_mechanism {
      name     = "verified_email"
      priority = 1
    }
  }
  tags = local.tags
}
resource "aws_cognito_user_pool_client" "api" {
  name                          = "${local.name}-api"
  user_pool_id                  = aws_cognito_user_pool.users.id
  generate_secret               = false
  explicit_auth_flows           = ["ALLOW_USER_SRP_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"]
  prevent_user_existence_errors = "ENABLED"
  access_token_validity         = 15
  id_token_validity             = 15
  refresh_token_validity        = 30
  token_validity_units {
    access_token  = "minutes"
    id_token      = "minutes"
    refresh_token = "days"
  }
}
resource "aws_cognito_user_group" "admins" {
  name         = "Admins"
  user_pool_id = aws_cognito_user_pool.users.id
  description  = "Course waitlist administrators"
}

resource "aws_ecs_cluster" "app" {
  name = local.name
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
  tags = local.tags
}
resource "aws_ecs_task_definition" "app" {
  family                   = local.name
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "1024"
  memory                   = "2048"
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn
  container_definitions = jsonencode([{
    name                   = "api", image = var.container_image, essential = true
    readonlyRootFilesystem = true
    cpu                    = 768
    memory                 = 1536
    dependsOn              = [{ containerName = "adot-collector", condition = "START" }]
    portMappings           = [{ containerPort = 8080, protocol = "tcp" }]
    secrets = [
      { name = "DB_USERNAME", valueFrom = "${var.app_db_secret_arn}:username::" },
      { name = "DB_PASSWORD", valueFrom = "${var.app_db_secret_arn}:password::" }
    ]
    environment = [
      { name = "ENVIRONMENT", value = var.environment },
      { name = "AUTH_REQUIRED", value = "true" },
      { name = "DB_HOST", value = aws_db_instance.db.address },
      { name = "DB_NAME", value = "waitlist" },
      { name = "AWS_REGION", value = var.aws_region },
      { name = "COGNITO_ISSUER", value = "https://cognito-idp.${var.aws_region}.amazonaws.com/${aws_cognito_user_pool.users.id}" },
      { name = "COGNITO_AUDIENCE", value = aws_cognito_user_pool_client.api.id },
      { name = "OTEL_SERVICE_NAME", value = "course-waitlist-api" },
      { name = "OTEL_EXPORTER_OTLP_ENDPOINT", value = "http://127.0.0.1:4317" },
      { name = "OTEL_EXPORTER_OTLP_PROTOCOL", value = "grpc" },
      { name = "OTEL_EXPORTER_OTLP_INSECURE", value = "true" },
      { name = "APP_VERSION", value = "ecs-task" },
      { name = "FORWARDED_ALLOW_IPS", value = local.vpc_cidr },
      { name = "OTEL_TRACE_SAMPLE_RATIO", value = "0.10" }
    ]
    logConfiguration = { logDriver = "awslogs", options = {
      awslogs-group  = aws_cloudwatch_log_group.app.name,
      awslogs-region = var.aws_region, awslogs-stream-prefix = "api"
    } }
    healthCheck = { command = ["CMD-SHELL", "python -c \"import urllib.request; urllib.request.urlopen('http://localhost:8080/health/live')\""],
    interval = 30, timeout = 5, retries = 3, startPeriod = 20 }
    }, {
    name              = "adot-collector"
    image             = var.adot_collector_image
    essential         = true
    cpu               = 256
    memoryReservation = 384
    command           = ["--config=/etc/ecs/ecs-default-config.yaml"]
    environment = [
      { name = "AWS_REGION", value = var.aws_region }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.app.name
        awslogs-region        = var.aws_region
        awslogs-stream-prefix = "adot"
      }
    }
    healthCheck = {
      command     = ["/healthcheck"]
      interval    = 30
      timeout     = 5
      retries     = 3
      startPeriod = 15
    }
  }])
  tags = local.tags
}

resource "aws_wafv2_web_acl" "app" {
  name  = "${local.name}-web-acl"
  scope = "REGIONAL"
  default_action {
    allow {}
  }
  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = "${local.name}-waf"
    sampled_requests_enabled   = true
  }
  rule {
    name     = "AWSManagedCommonRuleSet"
    priority = 10
    override_action {
      none {}
    }
    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesCommonRuleSet"
        vendor_name = "AWS"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "common-rules"
      sampled_requests_enabled   = true
    }
  }
  rule {
    name     = "AWSManagedKnownBadInputs"
    priority = 5
    override_action {
      none {}
    }
    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesKnownBadInputsRuleSet"
        vendor_name = "AWS"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "known-bad-inputs"
      sampled_requests_enabled   = true
    }
  }
  rule {
    # Count mode first: review false positives (for example VPN users) before switching to block.
    name     = "AWSManagedAnonymousIpList"
    priority = 6
    override_action {
      count {}
    }
    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesAnonymousIpList"
        vendor_name = "AWS"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "anonymous-ip-list"
      sampled_requests_enabled   = true
    }
  }
  rule {
    name     = "RateLimit"
    priority = 20
    action {
      block {}
    }
    statement {
      rate_based_statement {
        limit              = 1500
        aggregate_key_type = "IP"
      }
    }
    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "rate-limit"
      sampled_requests_enabled   = true
    }
  }
  tags = local.tags
}
resource "aws_wafv2_web_acl_association" "app" {
  resource_arn = aws_lb.app.arn
  web_acl_arn  = aws_wafv2_web_acl.app.arn
}
resource "aws_wafv2_web_acl_logging_configuration" "app" {
  resource_arn            = aws_wafv2_web_acl.app.arn
  log_destination_configs = [aws_cloudwatch_log_group.waf.arn]
  redacted_fields {
    single_header { name = "authorization" }
  }
  redacted_fields {
    single_header { name = "cookie" }
  }
}
resource "aws_appautoscaling_target" "ecs" {
  max_capacity       = var.ecs_max_capacity
  min_capacity       = var.desired_count
  resource_id        = "service/${aws_ecs_cluster.app.name}/${aws_ecs_service.app.name}"
  scalable_dimension = "ecs:service:DesiredCount"
  service_namespace  = "ecs"
}
resource "aws_appautoscaling_policy" "cpu" {
  name               = "${local.name}-cpu-scaling"
  policy_type        = "TargetTrackingScaling"
  resource_id        = aws_appautoscaling_target.ecs.resource_id
  scalable_dimension = aws_appautoscaling_target.ecs.scalable_dimension
  service_namespace  = aws_appautoscaling_target.ecs.service_namespace
  target_tracking_scaling_policy_configuration {
    target_value = 60
    predefined_metric_specification {
      predefined_metric_type = "ECSServiceAverageCPUUtilization"
    }
  }
}
resource "aws_appautoscaling_policy" "requests" {
  name               = "${local.name}-requests-scaling"
  policy_type        = "TargetTrackingScaling"
  resource_id        = aws_appautoscaling_target.ecs.resource_id
  scalable_dimension = aws_appautoscaling_target.ecs.scalable_dimension
  service_namespace  = aws_appautoscaling_target.ecs.service_namespace
  target_tracking_scaling_policy_configuration {
    target_value = 800
    predefined_metric_specification {
      predefined_metric_type = "ALBRequestCountPerTarget"
      resource_label         = "${aws_lb.app.arn_suffix}/${aws_lb_target_group.app.arn_suffix}"
    }
  }
}

resource "aws_sns_topic" "operations" {
  name              = "${local.name}-operations-alerts"
  kms_master_key_id = aws_kms_key.data.id
  tags              = local.tags
}
resource "aws_sns_topic_subscription" "email" {
  count     = var.alarm_email == "" ? 0 : 1
  topic_arn = aws_sns_topic.operations.arn
  protocol  = "email"
  endpoint  = var.alarm_email
}

resource "aws_cloudwatch_metric_alarm" "alb_5xx" {
  alarm_name          = "${local.name}-alb-5xx"
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HTTPCode_ELB_5XX_Count"
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = 3
  threshold           = 5
  comparison_operator = "GreaterThanOrEqualToThreshold"
  dimensions = {
    LoadBalancer = aws_lb.app.arn_suffix
  }
  treat_missing_data = "notBreaching"
  alarm_actions      = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
  ok_actions         = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
}
resource "aws_cloudwatch_metric_alarm" "error_budget_fast_burn" {
  alarm_name          = "${local.name}-slo-fast-burn"
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0.01
  evaluation_periods  = 2
  datapoints_to_alarm = 2
  treat_missing_data  = "notBreaching"
  alarm_description   = "Fast-burn alert: target 5xx ratio above 1% across consecutive five-minute periods."
  alarm_actions       = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
  metric_query {
    id          = "error_rate"
    expression  = "IF(requests>0, errors/requests, 0)"
    label       = "Target 5xx ratio"
    return_data = true
  }
  metric_query {
    id          = "requests"
    return_data = false
    metric {
      metric_name = "RequestCount"
      namespace   = "AWS/ApplicationELB"
      period      = 300
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.app.arn_suffix
      }
    }
  }
  metric_query {
    id          = "errors"
    return_data = false
    metric {
      metric_name = "HTTPCode_Target_5XX_Count"
      namespace   = "AWS/ApplicationELB"
      period      = 300
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.app.arn_suffix
        TargetGroup  = aws_lb_target_group.app.arn_suffix
      }
    }
  }
}
resource "aws_cloudwatch_metric_alarm" "error_budget_slow_burn" {
  alarm_name          = "${local.name}-slo-slow-burn"
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0.001
  evaluation_periods  = 3
  datapoints_to_alarm = 3
  treat_missing_data  = "notBreaching"
  alarm_description   = "Slow-burn alert: target 5xx ratio above 0.1% across consecutive one-hour periods."
  alarm_actions       = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
  metric_query {
    id          = "error_rate"
    expression  = "IF(requests>0, errors/requests, 0)"
    label       = "Target 5xx ratio"
    return_data = true
  }
  metric_query {
    id          = "requests"
    return_data = false
    metric {
      metric_name = "RequestCount"
      namespace   = "AWS/ApplicationELB"
      period      = 3600
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.app.arn_suffix
      }
    }
  }
  metric_query {
    id          = "errors"
    return_data = false
    metric {
      metric_name = "HTTPCode_Target_5XX_Count"
      namespace   = "AWS/ApplicationELB"
      period      = 3600
      stat        = "Sum"
      dimensions = {
        LoadBalancer = aws_lb.app.arn_suffix
        TargetGroup  = aws_lb_target_group.app.arn_suffix
      }
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "rds_cpu" {
  alarm_name          = "${local.name}-rds-high-cpu"
  namespace           = "AWS/RDS"
  metric_name         = "CPUUtilization"
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 2
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  dimensions = {
    DBInstanceIdentifier = aws_db_instance.db.id
  }
  treat_missing_data = "notBreaching"
  alarm_actions      = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
}
resource "aws_cloudwatch_metric_alarm" "ecs_cpu" {
  alarm_name          = "${local.name}-ecs-high-cpu"
  namespace           = "AWS/ECS"
  metric_name         = "CPUUtilization"
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 2
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  dimensions = {
    ClusterName = aws_ecs_cluster.app.name
    ServiceName = aws_ecs_service.app.name
  }
  treat_missing_data = "notBreaching"
  alarm_actions      = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
}

resource "aws_cloudwatch_metric_alarm" "alb_latency" {
  alarm_name          = "${local.name}-alb-p95-latency"
  namespace           = "AWS/ApplicationELB"
  metric_name         = "TargetResponseTime"
  extended_statistic  = "p95"
  period              = 60
  evaluation_periods  = 5
  threshold           = 0.5
  comparison_operator = "GreaterThanThreshold"
  dimensions = {
    LoadBalancer = aws_lb.app.arn_suffix
    TargetGroup  = aws_lb_target_group.app.arn_suffix
  }
  treat_missing_data = "notBreaching"
  alarm_actions      = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
}
resource "aws_cloudwatch_metric_alarm" "healthy_hosts" {
  alarm_name          = "${local.name}-no-healthy-targets"
  namespace           = "AWS/ApplicationELB"
  metric_name         = "HealthyHostCount"
  statistic           = "Minimum"
  period              = 60
  evaluation_periods  = 2
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  dimensions = {
    LoadBalancer = aws_lb.app.arn_suffix
    TargetGroup  = aws_lb_target_group.app.arn_suffix
  }
  treat_missing_data = "breaching"
  alarm_actions      = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
}
resource "aws_cloudwatch_metric_alarm" "rds_connections" {
  alarm_name          = "${local.name}-rds-high-connections"
  namespace           = "AWS/RDS"
  metric_name         = "DatabaseConnections"
  statistic           = "Maximum"
  period              = 300
  evaluation_periods  = 2
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  dimensions = {
    DBInstanceIdentifier = aws_db_instance.db.id
  }
  treat_missing_data = "notBreaching"
  alarm_actions      = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
}
resource "aws_cloudwatch_metric_alarm" "rds_free_storage" {
  alarm_name          = "${local.name}-rds-low-free-storage"
  namespace           = "AWS/RDS"
  metric_name         = "FreeStorageSpace"
  statistic           = "Minimum"
  period              = 300
  evaluation_periods  = 2
  threshold           = 5368709120
  comparison_operator = "LessThanThreshold"
  dimensions = {
    DBInstanceIdentifier = aws_db_instance.db.id
  }
  treat_missing_data = "notBreaching"
  alarm_actions      = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
}
resource "aws_cloudwatch_metric_alarm" "ecs_memory" {
  alarm_name          = "${local.name}-ecs-high-memory"
  namespace           = "AWS/ECS"
  metric_name         = "MemoryUtilization"
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 2
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  dimensions = {
    ClusterName = aws_ecs_cluster.app.name
    ServiceName = aws_ecs_service.app.name
  }
  treat_missing_data = "notBreaching"
  alarm_actions      = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
}
resource "aws_cloudwatch_dashboard" "operations" {
  dashboard_name = "${local.name}-operations"
  dashboard_body = jsonencode({
    widgets = [
      {
        type = "metric", x = 0, y = 0, width = 12, height = 6,
        properties = {
          title = "ALB traffic and latency", view = "timeSeries", region = var.aws_region,
          metrics = [
            ["AWS/ApplicationELB", "RequestCount", "LoadBalancer", aws_lb.app.arn_suffix],
            ["AWS/ApplicationELB", "TargetResponseTime", "LoadBalancer", aws_lb.app.arn_suffix, "TargetGroup", aws_lb_target_group.app.arn_suffix, { stat = "p95", yAxis = "right" }],
            [".", "HTTPCode_ELB_5XX_Count", ".", ".", { stat = "Sum", yAxis = "right" }]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 0, width = 12, height = 6,
        properties = {
          title = "ECS capacity", view = "timeSeries", region = var.aws_region,
          metrics = [
            ["AWS/ECS", "CPUUtilization", "ClusterName", aws_ecs_cluster.app.name, "ServiceName", aws_ecs_service.app.name],
            [".", "MemoryUtilization", ".", ".", ".", "."]
          ]
        }
      },
      {
        type = "metric", x = 0, y = 6, width = 12, height = 6,
        properties = {
          title = "RDS health", view = "timeSeries", region = var.aws_region,
          metrics = [
            ["AWS/RDS", "CPUUtilization", "DBInstanceIdentifier", aws_db_instance.db.id],
            [".", "DatabaseConnections", ".", "."],
            [".", "FreeStorageSpace", ".", "."]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 6, width = 12, height = 6,
        properties = {
          title = "Healthy targets", view = "timeSeries", region = var.aws_region,
          metrics = [
            ["AWS/ApplicationELB", "HealthyHostCount", "LoadBalancer", aws_lb.app.arn_suffix, "TargetGroup", aws_lb_target_group.app.arn_suffix],
            [".", "UnHealthyHostCount", ".", ".", ".", "."]
          ]
        }
      },
      {
        type = "metric", x = 0, y = 12, width = 12, height = 6,
        properties = {
          title = "SLO error budget — target 5xx ratio", view = "timeSeries", region = var.aws_region,
          metrics = [
            { expression = "IF(requests>0, errors/requests, 0)", label = "Target 5xx ratio", id = "e1" },
            ["AWS/ApplicationELB", "RequestCount", "LoadBalancer", aws_lb.app.arn_suffix, { id = "requests", visible = false, stat = "Sum" }],
            ["AWS/ApplicationELB", "HTTPCode_Target_5XX_Count", "LoadBalancer", aws_lb.app.arn_suffix, "TargetGroup", aws_lb_target_group.app.arn_suffix, { id = "errors", visible = false, stat = "Sum" }]
          ],
          annotations = { horizontal = [{ label = "99.9% SLO error budget (0.1%)", value = 0.001 }] }
        }
      },
      {
        type = "metric", x = 12, y = 12, width = 12, height = 6,
        properties = {
          title = "Application telemetry (ADOT / OpenTelemetry)", view = "timeSeries", region = var.aws_region,
          metrics = [
            ["ECS/AWSOTel/Application", "http.server.request.count", { stat = "Sum" }],
            [".", "waitlist.enrollment.outcomes", { stat = "Sum" }],
            [".", "waitlist.promotions", { stat = "Sum" }]
          ]
        }
      },
      {
        type = "metric", x = 0, y = 18, width = 12, height = 6,
        properties = {
          title = "Application latency (OpenTelemetry)", view = "timeSeries", region = var.aws_region,
          metrics = [
            ["ECS/AWSOTel/Application", "http.server.request.duration", { stat = "p95" }]
          ]
        }
      }
    ]
  })
}

resource "aws_db_event_subscription" "operations" {
  name             = "${local.name}-rds-events"
  sns_topic        = aws_sns_topic.operations.arn
  source_type      = "db-instance"
  source_ids       = [aws_db_instance.db.id]
  event_categories = ["availability", "backup", "configuration change", "failover", "failure", "low storage", "maintenance"]
  enabled          = true
  tags             = local.tags
}

resource "aws_ecs_service" "app" {
  name                              = local.name
  cluster                           = aws_ecs_cluster.app.id
  task_definition                   = aws_ecs_task_definition.app.arn
  desired_count                     = var.desired_count
  launch_type                       = "FARGATE"
  health_check_grace_period_seconds = 60
  # Progressive delivery: CodeDeploy shifts traffic from the blue to the green task set in canary steps
  # and rolls back automatically on alarm. The deploy workflow creates CodeDeploy deployments instead of
  # calling UpdateService, so Terraform must not fight over the task definition or target group.
  deployment_controller {
    type = "CODE_DEPLOY"
  }
  network_configuration {
    subnets          = module.vpc.private_subnets
    security_groups  = [aws_security_group.app.id]
    assign_public_ip = false
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.app.arn
    container_name   = "api"
    container_port   = 8080
  }
  depends_on = [aws_lb_listener.https, aws_iam_role_policy_attachment.execution,
    aws_iam_role_policy.execution_secrets,
  aws_iam_role_policy.observability]
  lifecycle {
    ignore_changes = [task_definition, load_balancer, desired_count]
  }
  tags = local.tags
}

# Scheduled correctness check: runs the API image with the invariant command every five minutes.
resource "aws_cloudwatch_event_rule" "invariants" {
  name                = "${local.name}-invariants"
  schedule_expression = "rate(5 minutes)"
  tags                = local.tags
}
data "aws_iam_policy_document" "events_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["events.amazonaws.com"]
    }
  }
}
resource "aws_iam_role" "invariants_scheduler" {
  name               = "${local.name}-invariants-scheduler"
  assume_role_policy = data.aws_iam_policy_document.events_assume.json
  tags               = local.tags
}
resource "aws_iam_role_policy" "invariants_scheduler" {
  name = "${local.name}-invariants-scheduler"
  role = aws_iam_role.invariants_scheduler.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = ["ecs:RunTask"]
      Resource  = "arn:aws:ecs:${var.aws_region}:${data.aws_caller_identity.current.account_id}:task-definition/${local.name}:*"
      Condition = { ArnEquals = { "ecs:cluster" = aws_ecs_cluster.app.arn } }
      }, {
      Effect   = "Allow"
      Action   = ["iam:PassRole"]
      Resource = [aws_iam_role.execution.arn, aws_iam_role.task.arn]
    }]
  })
}
resource "aws_cloudwatch_event_target" "invariants" {
  rule     = aws_cloudwatch_event_rule.invariants.name
  arn      = aws_ecs_cluster.app.arn
  role_arn = aws_iam_role.invariants_scheduler.arn
  input = jsonencode({
    containerOverrides = [{ name = "api", command = ["python", "-m", "scripts.check_invariants"] }]
  })
  ecs_target {
    task_definition_arn = aws_ecs_task_definition.app.arn_without_revision
    launch_type         = "FARGATE"
    task_count          = 1
    network_configuration {
      subnets          = module.vpc.private_subnets
      security_groups  = [aws_security_group.app.id]
      assign_public_ip = false
    }
  }
}
resource "aws_cloudwatch_log_metric_filter" "invariant_violation" {
  name           = "${local.name}-invariant-violation"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "{ $.event = \"invariant_violation\" }"
  metric_transformation {
    name      = "InvariantViolations"
    namespace = "${local.name}/Correctness"
    value     = "1"
  }
}
resource "aws_cloudwatch_log_metric_filter" "invariant_check" {
  name           = "${local.name}-invariant-check"
  log_group_name = aws_cloudwatch_log_group.app.name
  pattern        = "{ $.event = \"invariant_check\" }"
  metric_transformation {
    name      = "InvariantChecks"
    namespace = "${local.name}/Correctness"
    value     = "1"
  }
}
resource "aws_cloudwatch_metric_alarm" "invariant_violation" {
  alarm_name          = "${local.name}-enrollment-invariant-violation"
  alarm_description   = "An enrollment correctness invariant failed (over capacity, duplicate, or eligible waiter with a free seat)."
  namespace           = "${local.name}/Correctness"
  metric_name         = "InvariantViolations"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
  ok_actions          = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
}
resource "aws_cloudwatch_metric_alarm" "invariant_job_missing" {
  alarm_name          = "${local.name}-invariant-job-not-running"
  alarm_description   = "The scheduled invariant check has not reported for 15 minutes."
  namespace           = "${local.name}/Correctness"
  metric_name         = "InvariantChecks"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 3
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  alarm_actions       = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
  ok_actions          = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
}

# ---------------------------------------------------------------------------
# Progressive delivery: CodeDeploy blue/green for ECS with canary traffic shifting and automatic rollback.
# ---------------------------------------------------------------------------
resource "aws_lb_target_group" "app_green" {
  # checkov:skip=CKV_AWS_378:Traffic from the ALB to tasks stays inside the VPC on private subnets; TLS to tasks would need per-task certificate management.
  name        = substr("${local.name}-green", 0, 32)
  port        = 8080
  protocol    = "HTTP"
  vpc_id      = module.vpc.vpc_id
  target_type = "ip"
  health_check {
    path                = "/health/ready"
    healthy_threshold   = 2
    unhealthy_threshold = 3
    interval            = 30
    matcher             = "200"
  }
  tags = local.tags
}

data "aws_iam_policy_document" "codedeploy_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["codedeploy.amazonaws.com"]
    }
  }
}
resource "aws_iam_role" "codedeploy" {
  name               = "${local.name}-codedeploy"
  assume_role_policy = data.aws_iam_policy_document.codedeploy_assume.json
  tags               = local.tags
}
resource "aws_iam_role_policy_attachment" "codedeploy" {
  role       = aws_iam_role.codedeploy.name
  policy_arn = "arn:aws:iam::aws:policy/AWSCodeDeployRoleForECS"
}

resource "aws_codedeploy_app" "app" {
  name             = local.name
  compute_platform = "ECS"
  tags             = local.tags
}

resource "aws_codedeploy_deployment_group" "app" {
  app_name              = aws_codedeploy_app.app.name
  deployment_group_name = "${local.name}-dg"
  service_role_arn      = aws_iam_role.codedeploy.arn
  # Shift 10% of traffic to the new version, bake for five minutes, then shift the rest.
  deployment_config_name = "CodeDeployDefault.ECSCanary10Percent5Minutes"

  deployment_style {
    deployment_option = "WITH_TRAFFIC_CONTROL"
    deployment_type   = "BLUE_GREEN"
  }

  blue_green_deployment_config {
    deployment_ready_option {
      action_on_timeout = "CONTINUE_DEPLOYMENT"
    }
    terminate_blue_instances_on_deployment_success {
      action                           = "TERMINATE"
      termination_wait_time_in_minutes = 15
    }
  }

  ecs_service {
    cluster_name = aws_ecs_cluster.app.name
    service_name = aws_ecs_service.app.name
  }

  load_balancer_info {
    target_group_pair_info {
      prod_traffic_route {
        listener_arns = [aws_lb_listener.https.arn]
      }
      target_group {
        name = aws_lb_target_group.app.name
      }
      target_group {
        name = aws_lb_target_group.app_green.name
      }
    }
  }

  auto_rollback_configuration {
    enabled = true
    events  = ["DEPLOYMENT_FAILURE", "DEPLOYMENT_STOP_ON_ALARM", "DEPLOYMENT_STOP_ON_REQUEST"]
  }

  alarm_configuration {
    enabled                   = true
    ignore_poll_alarm_failure = false
    alarms = [
      aws_cloudwatch_metric_alarm.alb_5xx.alarm_name,
      aws_cloudwatch_metric_alarm.error_budget_fast_burn.alarm_name,
    ]
  }
  tags = local.tags
}

# ---------------------------------------------------------------------------
# Error-budget tracking: score the availability budget hourly and alarm at the SLO.md thresholds.
# ---------------------------------------------------------------------------
resource "aws_cloudwatch_event_rule" "error_budget" {
  name                = "${local.name}-error-budget"
  schedule_expression = "rate(1 hour)"
  tags                = local.tags
}
resource "aws_cloudwatch_event_target" "error_budget" {
  rule     = aws_cloudwatch_event_rule.error_budget.name
  arn      = aws_ecs_cluster.app.arn
  role_arn = aws_iam_role.invariants_scheduler.arn
  input = jsonencode({
    containerOverrides = [{
      name = "api"
      command = ["python", "-m", "scripts.error_budget", "--load-balancer", aws_lb.app.arn_suffix,
      "--environment", var.environment, "--publish"]
    }]
  })
  ecs_target {
    task_definition_arn = aws_ecs_task_definition.app.arn_without_revision
    launch_type         = "FARGATE"
    task_count          = 1
    network_configuration {
      subnets          = module.vpc.private_subnets
      security_groups  = [aws_security_group.app.id]
      assign_public_ip = false
    }
  }
}
resource "aws_cloudwatch_metric_alarm" "error_budget_sre_review" {
  alarm_name          = "${local.name}-error-budget-75-percent"
  alarm_description   = "Error budget 75% consumed: SRE review and mitigation required before high-risk releases (SLO.md)."
  namespace           = "course-waitlist/SLO"
  metric_name         = "ErrorBudgetConsumedPercent"
  dimensions          = { Environment = var.environment }
  statistic           = "Maximum"
  period              = 3600
  evaluation_periods  = 1
  threshold           = 75
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
  ok_actions          = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
}
resource "aws_cloudwatch_metric_alarm" "error_budget_freeze" {
  alarm_name          = "${local.name}-error-budget-exhausted"
  alarm_description   = "Error budget exhausted: freeze non-emergency production changes until the SRE owner approves a recovery plan (SLO.md)."
  namespace           = "course-waitlist/SLO"
  metric_name         = "ErrorBudgetConsumedPercent"
  dimensions          = { Environment = var.environment }
  statistic           = "Maximum"
  period              = 3600
  evaluation_periods  = 1
  threshold           = 100
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
  ok_actions          = var.alarm_actions_enabled ? [aws_sns_topic.operations.arn] : []
}
