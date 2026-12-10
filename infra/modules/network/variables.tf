# A variable - Filled by each environment (envs/dev, envs/prod): goes into every name, e.g. runbook-assistant-dev
variable "environment" {
  description = "Environment name: dev or prod"
  type        = string
}