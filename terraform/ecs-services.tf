resource "aws_ecs_task_definition" "app" {
  for_each                 = toset(local.services)
  family                   = each.key
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "256"
  memory                   = "512"
  execution_role_arn       = aws_iam_role.task_execution[each.key].arn
  task_role_arn            = aws_iam_role.task[each.key].arn

  container_definitions = jsonencode([{
    name      = each.key
    image     = "${aws_ecr_repository.app[each.key].repository_url}:v1"
    essential = true

    portMappings = [{ containerPort = 80, protocol = "tcp" }]

    environment = [
      { name = "AWS_REGION", value = "ap-southeast-2" },
      each.key == "service1" ? { name = "ASSETS_BUCKET", value = aws_s3_bucket.assets.id } : { name = "ORDERS_TABLE", value = aws_dynamodb_table.orders.name }
    ]

    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = aws_cloudwatch_log_group.app[each.key].name
        "awslogs-region"        = "ap-southeast-2"
        "awslogs-stream-prefix" = "ecs"
      }
    }
  }])
}

resource "aws_ecs_service" "app" {
  for_each                          = toset(local.services)
  name                              = each.key
  cluster                           = aws_ecs_cluster.main.id
  task_definition                   = aws_ecs_task_definition.app[each.key].arn
  desired_count                     = 1
  launch_type                       = "FARGATE"
  health_check_grace_period_seconds = 60

  deployment_configuration {
    strategy             = "BLUE_GREEN"
    bake_time_in_minutes = 2
  }

  network_configuration {
    subnets          = aws_subnet.public[*].id
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.blue[each.key].arn
    container_name   = each.key
    container_port   = 80

    advanced_configuration {
      alternate_target_group_arn = aws_lb_target_group.green[each.key].arn
      production_listener_rule   = aws_lb_listener_rule.prod[each.key].arn
      test_listener_rule         = aws_lb_listener_rule.test[each.key].arn
      role_arn                   = aws_iam_role.ecs_infra.arn
    }
  }

  depends_on = [aws_iam_role_policy_attachment.ecs_infra]

  lifecycle {
    ignore_changes = [task_definition, load_balancer, desired_count]
  }
}