output "alb_dns_names" {
  value = { for name, lb in aws_lb.app : name => lb.dns_name }
}