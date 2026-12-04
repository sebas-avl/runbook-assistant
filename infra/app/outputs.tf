# Public URL of the app (the ALB's DNS name), printed after every apply
output "alb_url" {
  description = "Public URL of the app, through the load balancer"
  value       = "http://${aws_lb.main.dns_name}"
}