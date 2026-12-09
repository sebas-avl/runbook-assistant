# Operations

Step-by-step tasks for running this project on AWS: pushing a new image, starting and stopping a work session, and recovering if something breaks. Use it whenever you deploy or clean up.

All commands need an AWS CLI profile with the right permissions in the terminal tab (`export AWS_PROFILE=<your-profile>`).

## Push a new image to ECR

Every image is tagged with the short commit SHA, and tags are immutable: one commit, one image.

From `infra/persistent/`:

```bash
REPO=$(terraform output -raw repository_url)
TAG=$(git rev-parse --short HEAD)
REGISTRY=$(echo $REPO | cut -d/ -f1)
aws ecr get-login-password --region eu-north-1 \
  | docker login --username AWS --password-stdin $REGISTRY
```

From the repository root:

```bash
docker build --platform linux/amd64 -t $REPO:$TAG .
docker push $REPO:$TAG
```

Recompute `TAG` after every commit or merge: a shell variable does not update itself.

## Start a work session

From `infra/app/`, with a tag that is already in ECR:

```bash
terraform apply -var="image_tag=<sha>"
```

This creates the network, the NAT Gateway, the IAM roles, the ECS service with two tasks and the load balancer. Wait until both tasks are running:

```bash
aws ecs wait services-stable --cluster runbook-assistant --services runbook-assistant
aws logs tail /ecs/runbook-assistant --since 1h
```

The logs should end with `Uvicorn running on http://0.0.0.0:8000`. Without `--since`, `aws logs tail` shows only the last 10 minutes.

## Use the app

The load balancer's address changes with every `apply`; Terraform prints it as `alb_url`. From `infra/app/`:

```bash
URL=$(terraform output -raw alb_url)
curl $URL/health
```

The load balancer takes a minute or two to mark the tasks healthy; until then it answers `503`. The index lives in the S3 bucket and survives `destroy`, so `/ingest` is only needed the first time or after the documents change. `/ask` answers `Index not found` until it has run:

```bash
curl -X POST $URL/ingest -H "Content-Type: application/json" \
  -d '{"documents": ["pods.md", "deployments.md", "services.md"]}'
curl -X POST $URL/ask -H "Content-Type: application/json" \
  -d '{"question": "What is a Pod?"}'
```

`/ingest` takes about 2 minutes (one Bedrock call per chunk).

## Change a setting

Model IDs, the index bucket, `top-k` and `min-score` are SSM parameters, defined in `infra/app/ssm.tf`. ECS reads them only when a task starts, so a change needs a new deployment. From `infra/app/`:

```bash
terraform apply -var="image_tag=<sha>"
aws ecs update-service --cluster runbook-assistant --service runbook-assistant --force-new-deployment
aws ecs wait services-stable --cluster runbook-assistant --services runbook-assistant
```

## Query the logs

Each request writes one JSON line (`request_id`, `method`, `path`, `status`, `latency_ms`). In CloudWatch Logs Insights (Log Analytics in the new console), on the log group `/ecs/runbook-assistant`:

```
filter path = "/ask"
| stats count(*) as requests, avg(latency_ms) as avg_ms, max(latency_ms) as max_ms by status
```

## End a work session

The NAT Gateway and its Elastic IP bill by the hour. From `infra/app/`:

```bash
terraform destroy -var="image_tag=<sha>"
```

Then check that nothing is left running:

```bash
aws ecs list-clusters
aws ec2 describe-addresses
aws ec2 describe-nat-gateways --filter Name=state,Values=available
```

All three should return empty lists. The ECR images, the logs and the index bucket are in `infra/persistent/` and are not destroyed; logs are kept for 7 days.

## Recover the bootstrap state

`infra/bootstrap/` stores its state in the S3 bucket it creates. If the bucket is ever lost: remove the `backend` block, run `terraform init -migrate-state` to go back to local state, create the bucket again with `terraform apply`, and bring back any existing resources with `terraform import`.
