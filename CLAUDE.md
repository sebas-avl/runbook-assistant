# runbook-assistant

A FastAPI service that answers questions about technical documentation with
RAG on Amazon Bedrock and cites its sources. The app is deliberately small; the
repo is about deploying and operating it (Docker, Terraform, ECS, GitHub Actions,
later Kubernetes). README.md says what exists; docs/run-locally.md covers setup
and docs/operations.md the AWS tasks.

## Layout

```
main.py, ingestion.py, retrieval.py, generation.py   The app (FastAPI + RAG).
index_store.py      Saves and loads the index in S3 (used when INDEX_BUCKET is set).
data/docs/          Source docs (committed). data/index/ is built by /ingest.
eval/               Questions with expected sources, and the latest results.
.github/workflows/  CI: job test (ruff, pytest) and job scan (Trivy).
infra/bootstrap/    Terraform: the S3 bucket for remote state.
infra/persistent/   Terraform: what survives sessions (ECR, log group, index bucket).
infra/app/          Terraform: what bills by the hour (network, IAM roles, ECS, ALB).
                    Destroyed after every session.
docs/               Architecture diagram, run-locally and operations guides.
```

## Commands

- Install: `pip install -r requirements-dev.txt`
- Run: `uvicorn main:app --reload` from the repo root.
- Test: `pytest`. Lint: `ruff check .`
- Terraform (needs `AWS_PROFILE=runbook-dev`): `terraform fmt`, `validate`,
  `plan`. In `infra/app/`, pass the image tag: `-var="image_tag=<sha>"`.
- App logs on AWS: `aws logs tail /ecs/runbook-assistant --since 1h`
- App URL on AWS: `terraform output -raw alb_url` (from `infra/app/`).

## Things that will bite you

- **AWS settings live in the shell, not the repo.** `/ingest`, `/ask` and
  `scripts/bedrock_smoke.py` need `AWS_PROFILE`, `AWS_REGION`,
  `EMBEDDING_MODEL_ID` and `TEXT_MODEL_ID` in the same tab, or they fail with
  `KeyError: 'AWS_REGION'`.
- **Read required env vars (`os.environ[...]`) inside functions, never at import.**
  That is what lets `pytest` run without AWS. Optional ones, like `INDEX_BUCKET`
  in `main.py`, can be read at import with `os.environ.get`, which gives `None`. Tests must not call Bedrock or S3: monkeypatch where the
  function is used (`main.retrieve`, `ingestion.embed_text`), not where it is defined.
  For S3, patch `index_store.get_client` with `FakeS3` from `test_index_store.py`.
- **Don't name AWS scripts `test_*.py`.** pytest collects them and calls Bedrock.
- **The FAISS ids are list positions.** `metadata.json` must keep the same order
  as the vectors, or answers cite the wrong text.
- **`INDEX_BUCKET` decides where the index lives.** Set (on AWS): S3, through
  `index_store.py`, cached in memory and downloaded again only when the ETag of
  `index/metadata.json` changes, which is why `upload_index` writes it last.
  Not set (locally, in tests): `data/index/` on disk, reloaded on every request.
- **The task role can only read and write keys under `index/` in the index bucket**
  (`infra/app/iam.tf`). A new key prefix needs that policy updated. `s3:ListBucket`
  is there on purpose: without it S3 answers 403 instead of 404 when there is no
  index yet, and `/ask` returns 500 instead of "Index not found".
- **On AWS, the configuration comes from SSM** (`infra/app/ssm.tf`), passed to the
  container as `secrets` and read by ECS only when a task starts. A new value needs
  `terraform apply` and a new deployment (`aws ecs update-service --force-new-deployment`).
  `TOP_K` and `MIN_SCORE` also have defaults in `retrieval.py` for local runs and tests:
  keep them equal to `ssm.tf`. Changing `EMBEDDING_MODEL_ID` needs a new `/ingest`.
- **Each request is logged as one JSON line by the middleware in `main.py`.** uvicorn's
  own access log is off (`--no-access-log` in the `Dockerfile`), and successful
  `/health` checks are not logged. Tests read the line with `caplog`.
- **`MIN_SCORE` (0.25) was tuned on 6 questions.** After changing it, the
  chunking or `k`, rerun `eval/` and record the results.
- **App packages go in `requirements.txt`, test tools in `requirements-dev.txt`.**
  Never `pip freeze > requirements.txt`: test tools would end up in the image.
- **Build for `linux/amd64`.** Fargate runs x86; an ARM image will not start.
- **The image copies only `*.py` from the root and `data/docs/`, and runs as
  `appuser`, who can only write to `data/index/`.** A new folder needs its own
  `COPY` (and a `chown` if the app writes to it).
- **`main` is protected; the required checks are the CI job names (`test`,
  `scan`).** Renaming a job blocks every merge. Fix CRITICAL findings from `scan`
  by upgrading the package, never by loosening Trivy.
- **Nothing persistent goes in `infra/app/`.** ECR, logs and data belong in
  `infra/persistent/`.
- **ECR tags are immutable and `image_tag` must already be pushed.** One commit,
  one image; a missing tag fails with `CannotPullContainerError`.
- **The log group name is written by hand in `ecs.tf`.** It must match
  `infra/persistent/logs.tf`, or the task fails to start.
- **A new Bedrock model needs the task role updated** (`infra/app/iam.tf`).
  An inference profile (`eu.` prefix) needs the profile and the model in every
  region it routes to.
- **Terraform writes only what the IAM policy `runbook-terraform` allows.** A new
  AWS service needs that policy updated first; add permissions from the
  `AccessDenied` message.
- **`/ingest` takes about 2 minutes behind the ALB.** The ALB's `idle_timeout`
  (180 s in `alb.tf`) must stay above that, or the client gets a 504 while the
  task keeps working.
- **`docs/network.png` must match `network.tf`.** Update both in the same PR.
- **The README states only what exists.** Update its Status, "What this project
  shows" and Key decisions in the same PR as the change.

## Working agreement

Code, comments and commits in English. One logical change per commit. Work on a
branch and merge through a pull request. Ask before creating, changing or
destroying AWS resources.
