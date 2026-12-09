# ECS: the cluster, task definition and service that run the app on Fargate

resource "aws_ecs_cluster" "main" {
  name = "runbook-assistant"

  tags = { Name = "runbook-assistant" }
}

# The ECR repository lives in infra/persistent: read it, don't create it
data "aws_ecr_repository" "app" {
  name = "runbook-assistant"
}

# The index bucket lives in infra/persistent: read it, don't create it
data "aws_s3_bucket" "index" {
  bucket = "runbook-assistant-index-sebas-avl"
}

#Task definition: how to run the container 

resource "aws_ecs_task_definition" "app" {
  family                   = "runbook-assistant"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn

  runtime_platform {
    operating_system_family = "LINUX"
    cpu_architecture        = "X86_64"
  }

  container_definitions = jsonencode([
    {
      name      = "app"
      image     = "${data.aws_ecr_repository.app.repository_url}:${var.image_tag}"
      essential = true

      portMappings = [
        { containerPort = 8000, protocol = "tcp" }
      ]

      # Only where the task runs. The app configuration comes from SSM (ssm.tf)
      environment = [
        { name = "AWS_REGION", value = "eu-north-1" }
      ]

      # ECS reads each parameter when the task starts and sets it as an env var: text-model-id -> TEXT_MODEL_ID
      secrets = [
        for key, p in aws_ssm_parameter.app : {
          name      = upper(replace(key, "-", "_"))
          valueFrom = p.arn
        }
      ]

      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = "/ecs/runbook-assistant"
          "awslogs-region"        = "eu-north-1"
          "awslogs-stream-prefix" = "ecs"
        }
      }
    }
  ])

  tags = { Name = "runbook-assistant" }
}

# Service: keeps 2 tasks running in the private subnets, one per AZ

resource "aws_ecs_service" "app" {
  name            = "runbook-assistant"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.app.arn
  desired_count   = 2
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = [aws_subnet.private_a.id, aws_subnet.private_b.id]
    security_groups  = [aws_security_group.service.id]
    assign_public_ip = false
  }

  # Register every task (IP) this "service" starts in the ALB's target group

  load_balancer {
    target_group_arn = aws_lb_target_group.app.arn
    container_name   = "app"
    container_port   = 8000
  }

  # AWS refuses to attach a target group that has no listener yet: create the listener first
  depends_on = [aws_lb_listener.http]

  tags = { Name = "runbook-assistant" }
}