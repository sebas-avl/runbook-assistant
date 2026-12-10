# What the service module needs from the network: a module can't see inside another, so it is returned here

# Used by the target group of the load balancer
output "vpc_id" {
  description = "ID of the VPC"
  value       = aws_vpc.main.id
}

# Used by the load balancer: one public subnet per AZ
output "public_subnet_ids" {
  description = "Public subnets, one per AZ"
  value       = [aws_subnet.public_a.id, aws_subnet.public_b.id]
}

# Used by the ECS tasks: one private subnet per AZ
output "private_subnet_ids" {
  description = "Private subnets, one per AZ"
  value       = [aws_subnet.private_a.id, aws_subnet.private_b.id]
}

# Used by the load balancer
output "alb_security_group_id" {
  description = "Security group of the load balancer"
  value       = aws_security_group.alb.id
}

# Used by the ECS tasks
output "service_security_group_id" {
  description = "Security group of the ECS service"
  value       = aws_security_group.service.id
}