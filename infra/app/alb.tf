# ALB: the only public entry point. HTTP on port 80, forwards to the ECS task on 8000 

resource "aws_lb" "main" {
  name               = "runbook-assistant"
  load_balancer_type = "application"
  internal           = false # public: reachable from the internet
  subnets            = [aws_subnet.public_a.id, aws_subnet.public_b.id]
  security_groups    = [aws_security_group.alb.id]
  idle_timeout       = 180 # /ingest calls Titan ~190 times and takes about 2 minutes; the default 60 s cuts it with a 504

  tags = { Name = "runbook-assistant" }
}

# Target group: the tasks the ALB forwards to, checked with GET /health

resource "aws_lb_target_group" "app" {
  name                 = "runbook-assistant"
  port                 = 8000
  protocol             = "HTTP"
  target_type          = "ip" # Fargate with awsvpc: each task has its own ENI and IP (EC2 would use "instance")
  vpc_id               = aws_vpc.main.id
  deregistration_delay = 30 # default is 300 s. Requests are short, so destroy and deploys stay fast

  health_check {
    path    = "/health"
    matcher = "200"
  }

  tags = { Name = "runbook-assistant" }
}

# Listener: port 80, forwards every request to the target group

resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.main.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.app.arn
  }

  tags = {
    Name = "runbook-assistant"
  }
}