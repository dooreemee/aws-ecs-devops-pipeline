resource "aws_ecs_cluster" "main" {
  name = "devops-cluster"
}

resource "aws_cloudwatch_log_group" "app" {
  for_each          = toset(local.services)
  name              = "/ecs/${each.key}"
  retention_in_days = 7
}