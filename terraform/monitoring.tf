resource "aws_cloudwatch_dashboard" "main" {
  dashboard_name = "devops-ecs-dashboard"

  dashboard_body = jsonencode({
    widgets = [
      {
        type = "metric", x = 0, y = 0, width = 12, height = 6
        properties = {
          title  = "ECS CPU utilisation (%)"
          region = "ap-southeast-2"
          stat   = "Average"
          period = 60
          metrics = [for s in local.services :
            ["AWS/ECS", "CPUUtilization", "ClusterName", aws_ecs_cluster.main.name, "ServiceName", aws_ecs_service.app[s].name]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 0, width = 12, height = 6
        properties = {
          title  = "ECS memory utilisation (%)"
          region = "ap-southeast-2"
          stat   = "Average"
          period = 60
          metrics = [for s in local.services :
            ["AWS/ECS", "MemoryUtilization", "ClusterName", aws_ecs_cluster.main.name, "ServiceName", aws_ecs_service.app[s].name]
          ]
        }
      },
      {
        type = "metric", x = 0, y = 6, width = 12, height = 6
        properties = {
          title  = "ALB request count"
          region = "ap-southeast-2"
          stat   = "Sum"
          period = 60
          metrics = [for s in local.services :
            ["AWS/ApplicationELB", "RequestCount", "LoadBalancer", aws_lb.app[s].arn_suffix]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 6, width = 12, height = 6
        properties = {
          title  = "Healthy targets (blue and green)"
          region = "ap-southeast-2"
          stat   = "Average"
          period = 60
          metrics = concat(
            [for s in local.services :
              ["AWS/ApplicationELB", "HealthyHostCount", "TargetGroup", aws_lb_target_group.blue[s].arn_suffix, "LoadBalancer", aws_lb.app[s].arn_suffix, { label = "${s} blue" }]
            ],
            [for s in local.services :
              ["AWS/ApplicationELB", "HealthyHostCount", "TargetGroup", aws_lb_target_group.green[s].arn_suffix, "LoadBalancer", aws_lb.app[s].arn_suffix, { label = "${s} green" }]
            ]
          )
        }
      },
      {
        type = "alarm", x = 0, y = 12, width = 24, height = 4
        properties = {
          title = "Autoscaling alarms"
          alarms = concat(
            [for s in local.services : aws_cloudwatch_metric_alarm.cpu_high[s].arn],
            [for s in local.services : aws_cloudwatch_metric_alarm.cpu_low[s].arn]
          )
        }
      }
    ]
  })
}