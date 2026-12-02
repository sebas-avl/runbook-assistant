# Run it locally

How to run the API on your machine, directly or in Docker. It calls Amazon Bedrock, so you need an AWS account; to deploy it to AWS instead, see [operations.md](operations.md).

## Requirements

- Python 3.12
- An AWS account with Amazon Bedrock access in `eu-north-1` to Titan Text Embeddings V2 and Amazon Nova Lite
- An AWS CLI profile with permission to call `bedrock:InvokeModel`

## Install

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configure

```bash
export AWS_PROFILE=<your-profile>
export AWS_REGION=eu-north-1
export EMBEDDING_MODEL_ID=amazon.titan-embed-text-v2:0
export TEXT_MODEL_ID=eu.amazon.nova-lite-v1:0
```

> [!WARNING]
> Set these variables in every terminal tab that runs the app. A new tab starts without them and the app fails with `KeyError: 'AWS_REGION'`. No credentials are stored in the repository.

## Start the API

Run it from the repository root (paths are relative):

```bash
uvicorn main:app --reload
```

## Build the index

In a second terminal tab:

```bash
curl -X POST localhost:8000/ingest \
  -H "Content-Type: application/json" \
  -d '{"documents": ["pods.md", "deployments.md", "services.md"]}'
```

This calls Titan once per chunk (about 190 calls) and takes about two minutes. Expected answer:

```json
{"status":"ok","documents_count":3,"chunks_count":191}
```

To index your own documents, put Markdown or plain-text files in `data/docs/` and list their names in the request. Each call rebuilds the index from only the files you list.

Chunking and the `0.25` threshold were tuned on the Kubernetes documents; with other documents, retrieval quality may drop (see `eval/results.md`).

## Ask a question

```bash
curl -X POST localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What is a Pod?"}'
```

The answer comes with its sources (`"sources": ["pods.md"]`). A question the documents cannot answer returns `"I don't know"` without calling the text model.

> [!NOTE]
> `/ingest` and `/ask` call Amazon Bedrock and are billed to your AWS account (a few cents for these three documents).

## Run with Docker

```bash
docker build --platform linux/amd64 -t runbook-assistant:dev .
docker run --rm -p 8000:8000 \
  -v ~/.aws:/home/appuser/.aws:ro \
  -e AWS_PROFILE=<your-profile> \
  -e AWS_REGION=eu-north-1 \
  -e EMBEDDING_MODEL_ID=amazon.titan-embed-text-v2:0 \
  -e TEXT_MODEL_ID=eu.amazon.nova-lite-v1:0 \
  runbook-assistant:dev
```

On an Apple Silicon Mac, Docker warns that the image platform (`linux/amd64`) does not match the host; the image is built for AWS Fargate and runs emulated, a bit slower.

The image contains no credentials: your AWS profile is mounted read-only when the container starts. Build the index with `POST /ingest` as above; it lives inside the container and is lost when the container is removed.
