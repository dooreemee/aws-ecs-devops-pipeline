locals {
  services = ["service1", "service2"]
}

resource "aws_lb" "app" {
  for_each           = toset(local.services)
  name               = "${each.key}-alb"
  load_balancer_type = "application"
  internal           = false
  subnets            = aws_subnet.public[*].id
  security_groups    = [aws_security_group.alb.id]

  tags = { Name = "${each.key}-alb" }
}

resource "aws_lb_target_group" "blue" {
  for_each             = toset(local.services)
  name                 = "${each.key}-blue"
  port                 = 80
  protocol             = "HTTP"
  target_type          = "ip"
  vpc_id               = aws_vpc.main.id
  deregistration_delay = 30

  health_check {
    path                = "/health"
    matcher             = "200"
    interval            = 15
    timeout             = 5
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }
}

resource "aws_lb_target_group" "green" {
  for_each             = toset(local.services)
  name                 = "${each.key}-green"
  port                 = 80
  protocol             = "HTTP"
  target_type          = "ip"
  vpc_id               = aws_vpc.main.id
  deregistration_delay = 30

  health_check {
    path                = "/health"
    matcher             = "200"
    interval            = 15
    timeout             = 5
    healthy_threshold   = 2
    unhealthy_threshold = 3
  }
}

# Production listener: HTTPS on 443
resource "aws_lb_listener" "prod" {
  for_each          = toset(local.services)
  load_balancer_arn = aws_lb.app[each.key].arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = aws_acm_certificate.alb.arn

  default_action {
    type = "fixed-response"
    fixed_response {
      content_type = "text/plain"
      message_body = "Not found"
      status_code  = "404"
    }
  }
}

# Port 80 redirects to HTTPS
resource "aws_lb_listener" "http_redirect" {
  for_each          = toset(local.services)
  load_balancer_arn = aws_lb.app[each.key].arn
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

# Test listener for the green version (blue/green)
resource "aws_lb_listener" "test" {
  for_each          = toset(local.services)
  load_balancer_arn = aws_lb.app[each.key].arn
  port              = 8080
  protocol          = "HTTP"

  default_action {
    type = "fixed-response"
    fixed_response {
      content_type = "text/plain"
      message_body = "Not found"
      status_code  = "404"
    }
  }
}

resource "aws_lb_listener_rule" "prod" {
  for_each     = toset(local.services)
  listener_arn = aws_lb_listener.prod[each.key].arn
  priority     = 1

  action {
    type = "forward"
    forward {
      target_group {
        arn    = aws_lb_target_group.blue[each.key].arn
        weight = 100
      }
      target_group {
        arn    = aws_lb_target_group.green[each.key].arn
        weight = 0
      }
    }
  }

  condition {
    path_pattern {
      values = ["/*"]
    }
  }

  lifecycle {
    ignore_changes = [action[0].forward]
  }
}

resource "aws_lb_listener_rule" "test" {
  for_each     = toset(local.services)
  listener_arn = aws_lb_listener.test[each.key].arn
  priority     = 1

  action {
    type = "forward"
    forward {
      target_group {
        arn    = aws_lb_target_group.blue[each.key].arn
        weight = 0
      }
      target_group {
        arn    = aws_lb_target_group.green[each.key].arn
        weight = 100
      }
    }
  }

  condition {
    path_pattern {
      values = ["/*"]
    }
  }

  lifecycle {
    ignore_changes = [action[0].forward]
  }
}