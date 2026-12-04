# Runbook Assistant

[![CI](https://github.com/sebas-avl/runbook-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/sebas-avl/runbook-assistant/actions/workflows/ci.yml)

A small RAG service on Amazon Bedrock that answers questions about technical documentation and cites its sources. The app is deliberately simple: this repository is about how it is tested, packaged, deployed and operated on AWS.

> **Status:** the service runs on ECS Fargate in private subnets, behind an Application Load Balancer that is its only public entry point, all deployed with Terraform.
>
> **Next:** the index in S3, configuration in SSM Parameter Store, deployments from GitHub Actions with OIDC, and later Kubernetes.

## What this project shows

- **Containers:** a small, non-root Docker image built for `linux/amd64`, the architecture Fargate runs.
- **CI:** GitHub Actions runs lint and tests on every pull request and blocks the merge if Trivy finds a critical vulnerability; `main` is protected.
- **Infrastructure as code:** Terraform with remote state in S3 and native locking, split into three roots by lifecycle.
- **AWS networking:** a VPC across two availability zones, public and private subnets, a NAT Gateway and security groups that only let the load balancer reach the service.
- **AWS compute and security:** ECR with immutable tags, ECS Fargate behind an Application Load Balancer with health checks, least-privilege IAM roles (the app can only call its two Bedrock models) and logs in CloudWatch.
- **The app:** FastAPI, Amazon Bedrock (Titan embeddings and Nova Lite), a FAISS index, tests that run without AWS credentials and a small evaluation set.

## Architecture

![AWS architecture](docs/network.png)

The diagram shows the finished AWS stage; **Status** above says what is built today. The load balancer in the public subnets is the only entry point. The containers run in private subnets with no public IP and reach Bedrock, ECR, S3, SSM and CloudWatch through a single NAT Gateway. Deployments come from GitHub Actions with OIDC, without stored AWS keys. Details: [docs/network.md](docs/network.md).

## Key decisions

| Decision | Why |
|---|---|
| ECS Fargate, not EC2 or EKS | No servers to manage, billed per second. Kubernetes comes later as its own stage. |
| One NAT Gateway, not one per zone | Cost. Production would use one per availability zone. |
| Three Terraform roots: `bootstrap`, `persistent`, `app` | Different lifecycles. `app` bills by the hour and is destroyed after every session; the image repository and the logs survive. |
| S3 native state locking, no DynamoDB | The DynamoDB lock is deprecated in the S3 backend. |
| Image tag = commit SHA, immutable | Every deployment is traceable to a commit, and a tag can never point to a different image. |
| Separate execution and task roles | ECS pulls the image and writes the logs with one; the app calls Bedrock with the other. Neither can do the other's job. |
| One task until the index is in S3 | While the index is on the container's disk, a second task would not have it. Two tasks, one per zone, come once the app is stateless. |
| HTTP on the ALB's AWS address, no custom domain | The demo is started on request and destroyed afterwards, so there is no domain to keep in sync. Production would use HTTPS with an ACM certificate and a domain. |
| FAISS inside the app, not a vector database | Three documents and about 190 chunks: an extra service would add cost and nothing else. |

## Costs

Everything that bills by the hour lives in `infra/app/` and is destroyed after every work session. A session of a few hours costs well under 1 USD, mostly the NAT Gateway and the load balancer (estimate from AWS list prices). Left running for a whole month, it would cost about 70 USD, which is why it is destroyed.

## Run it

- **Locally or with Docker:** [docs/run-locally.md](docs/run-locally.md)
- **On AWS (deploy and clean up):** [docs/operations.md](docs/operations.md)

## How it works

```mermaid
flowchart LR
    D[data/docs/*.md] -->|/ingest: chunks| T1[Titan embeddings]
    T1 --> I[(FAISS index)]
    Q[Question] -->|/ask| T2[Titan embedding]
    T2 --> S{Best score >= 0.25?}
    I --> S
    S -->|yes| N[Nova Lite] --> A[Answer + sources]
    S -->|no| K["I don't know"]
```

- `POST /ingest` reads documents from `data/docs/`, splits them into chunks, turns each chunk into a vector with Titan Text Embeddings V2 and stores the vectors in a FAISS index (`data/index/`).
- `POST /ask` turns the question into a vector, finds the 3 closest chunks and, if the best one is relevant enough (`MIN_SCORE = 0.25`), asks Amazon Nova Lite to answer using only those chunks. Otherwise it answers "I don't know" without calling the model.
- `GET /health` reports that the service is up.

## Testing and evaluation

```bash
pip install -r requirements-dev.txt
pytest --cov=. --cov-report=term-missing
ruff check .
```

The tests replace the Bedrock calls with fakes, so they run without AWS credentials, as they will in CI. Coverage is 97%; the only uncovered lines are the real Bedrock calls, which are checked by hand.

`eval/questions.md` holds 6 questions with their expected sources (5 about Kubernetes, 1 off-topic); `eval/results.md` records the latest run: 6 of 6 correct. The `0.25` threshold was calibrated on those 6 questions only.

## License

The code is under the [MIT License](LICENSE). The documents in `data/docs/` come from the Kubernetes documentation under CC BY 4.0; see [`data/docs/ATTRIBUTION.md`](data/docs/ATTRIBUTION.md). This project is not affiliated with the Kubernetes project or the CNCF.
