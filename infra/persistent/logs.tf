# CloudWatch Logs: the app's log group. Kept across sessions so logs survive destroy

resource "aws_cloudwatch_log_group" "app" {
  name              = "/ecs/runbook-assistant"
  retention_in_days = 7

  tags = {
    Name = "runbook-assistant"
  }
}