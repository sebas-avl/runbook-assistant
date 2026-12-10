# Who is running Terraform: used to build ARNs without writing the account ID in the repo
data "aws_caller_identity" "current" {}

# Execution role: used by ECS itself to pull the image from ECR, write the logs and read the app configuration from SSM

resource "aws_iam_role" "execution" {
  name = "runbook-assistant-execution"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })

  tags = {
    Name = "runbook-assistant-execution"
  }
}

resource "aws_iam_role_policy" "execution" {
  name = "pull-image-write-logs-read-config"
  role = aws_iam_role.execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "EcrLogin"
        Effect   = "Allow"
        Action   = "ecr:GetAuthorizationToken"
        Resource = "*"
      },
      {
        Sid    = "PullImage"
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:GetDownloadUrlForLayer",
          "ecr:BatchGetImage"
        ]
        Resource = "arn:aws:ecr:eu-north-1:${data.aws_caller_identity.current.account_id}:repository/runbook-assistant"
      },
      {
        Sid    = "WriteLogs"
        Effect = "Allow"
        Action = [
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = "arn:aws:logs:eu-north-1:${data.aws_caller_identity.current.account_id}:log-group:/ecs/runbook-assistant:*"
      },
      {
        # ECS reads the app configuration from SSM when a task starts
        Sid      = "ReadAppParameters"
        Effect   = "Allow"
        Action   = "ssm:GetParameters"
        Resource = [for p in aws_ssm_parameter.app : p.arn]
      }
    ]
  })
}

# Task role: used by the app's code (boto3) to call Bedrock and the index bucket

resource "aws_iam_role" "task" {
  name = "runbook-assistant-task"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })

  tags = {
    Name = "runbook-assistant-task"
  }
}

#Policy to the role: Bedrock

resource "aws_iam_role_policy" "task" {
  name = "invoke-bedrock-models"
  role = aws_iam_role.task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "InvokeTitanEmbeddings"
        Effect   = "Allow"
        Action   = "bedrock:InvokeModel"
        Resource = "arn:aws:bedrock:eu-north-1::foundation-model/amazon.titan-embed-text-v2:0"
      },
      {
        Sid      = "InvokeNovaLiteProfile"
        Effect   = "Allow"
        Action   = "bedrock:InvokeModel"
        Resource = "arn:aws:bedrock:eu-north-1:${data.aws_caller_identity.current.account_id}:inference-profile/eu.amazon.nova-lite-v1:0"
      },
      {
        Sid    = "InvokeNovaLiteThroughProfile"
        Effect = "Allow"
        Action = "bedrock:InvokeModel"
        Resource = [
          "arn:aws:bedrock:eu-central-1::foundation-model/amazon.nova-lite-v1:0",
          "arn:aws:bedrock:eu-north-1::foundation-model/amazon.nova-lite-v1:0",
          "arn:aws:bedrock:eu-west-1::foundation-model/amazon.nova-lite-v1:0",
          "arn:aws:bedrock:eu-west-3::foundation-model/amazon.nova-lite-v1:0"
        ]
        Condition = {
          StringEquals = {
            "bedrock:InferenceProfileArn" = "arn:aws:bedrock:eu-north-1:${data.aws_caller_identity.current.account_id}:inference-profile/eu.amazon.nova-lite-v1:0"
          }
        }
      }
    ]
  })
}

#Policy to the role: S3 bucket access (index out and in)

resource "aws_iam_role_policy" "task_index" {
  name = "read-write-index-bucket"
  role = aws_iam_role.task.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ReadWriteIndexObjects"
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject"]
        Resource = "${data.aws_s3_bucket.index.arn}/index/*"
      },
      {
        # Without it, S3 answers 403 instead of 404 while there is no index yet
        Sid      = "ListIndexBucket"
        Effect   = "Allow"
        Action   = "s3:ListBucket"
        Resource = data.aws_s3_bucket.index.arn
      }
    ]
  })
}