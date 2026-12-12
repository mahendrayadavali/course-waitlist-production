variable "aws_region" {
  type    = string
  default = "ap-south-1"
}
variable "project" {
  type    = string
  default = "course-waitlist"
}
variable "environment" {
  type    = string
  default = "prod"
}
variable "container_image" {
  type        = string
  description = "Immutable ECR image URI tagged by commit SHA"
}
variable "acm_certificate_arn" {
  type        = string
  description = "ACM certificate ARN in the ALB region"
}
variable "desired_count" {
  type    = number
  default = 2
}
variable "db_instance_class" {
  type    = string
  default = "db.t4g.small"
}

variable "app_db_secret_arn" {
  type        = string
  description = "Secrets Manager ARN containing the least-privilege waitlist_app DB username/password JSON"
}

variable "alarm_email" {
  type        = string
  default     = ""
  description = "Optional email endpoint for CloudWatch alarm notifications; recipient must confirm SNS subscription."
}
variable "adot_collector_image" {
  type        = string
  default     = "public.ecr.aws/aws-observability/aws-otel-collector:v0.51.0"
  description = "Pin this image to an approved immutable digest for production."
}
variable "ecs_max_capacity" {
  type    = number
  default = 8
}
variable "alarm_actions_enabled" {
  type    = bool
  default = true
}

variable "availability_zones" {
  type        = list(string)
  default     = ["ap-south-1a", "ap-south-1b"]
  description = "Exactly two AZs in aws_region for the VPC subnets; pinned so plans do not drift when AWS adds a zone."
  validation {
    condition     = length(var.availability_zones) == 2
    error_message = "Provide exactly two availability zones."
  }
}
