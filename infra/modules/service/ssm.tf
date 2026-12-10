# App configuration in SSM Parameter Store: ECS reads it when a task starts

#Defining the variables (names) and its values
locals {
  app_config = {
    "text-model-id"      = "eu.amazon.nova-lite-v1:0"
    "embedding-model-id" = "amazon.titan-embed-text-v2:0"
    "index-bucket"       = data.aws_s3_bucket.index.id
    "top-k"              = "3"
    "min-score"          = "0.25"
  }
}

#Creating the ssm parameters using each variable (key) and its values

resource "aws_ssm_parameter" "app" {
  for_each = local.app_config

  name  = "/runbook-assistant/${each.key}"
  type  = "String"
  value = each.value

  tags = {
    Name = "runbook-assistant"
  }
}