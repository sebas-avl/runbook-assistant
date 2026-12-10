variable "image_tag" {
  description = "Tag of the app image in ECR (the short commit SHA)"
  type        = string
}

# The network this service runs in: given by the environment, from the outputs of modules/network

variable "vpc_id" {
  description = "ID of the VPC"
  type        = string
}

variable "public_subnet_ids" {
  description = "Public subnets, one per AZ (for the load balancer)"
  type        = list(string)
}

variable "private_subnet_ids" {
  description = "Private subnets, one per AZ (for the ECS tasks)"
  type        = list(string)
}

variable "alb_security_group_id" {
  description = "Security group of the load balancer"
  type        = string
}

variable "service_security_group_id" {
  description = "Security group of the ECS service"
  type        = string
}