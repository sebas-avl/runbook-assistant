import json
import logging
import os
import sys
import time
import uuid
from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException, Request

from generation import build_prompt, generate_answer
from ingestion import ingest_documents
from models import AskRequest, AskResponse, IngestRequest, IngestResponse
from retrieval import has_relevant_context, retrieve

app = FastAPI()

DOCS_DIR = "data/docs"
INDEX_DIR = "data/index"
# Set in AWS: the index lives in S3. Unset (local runs, tests): it lives in INDEX_DIR
INDEX_BUCKET = os.environ.get("INDEX_BUCKET")

# One JSON line per request on stdout: ECS sends stdout to CloudWatch Logs, and Logs Insights reads its fields
logger = logging.getLogger("runbook")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler(sys.stdout))

# Runs around every request, so every endpoint is logged without changing any of them
@app.middleware("http")
async def log_request(request: Request, call_next):
    # A random ID per request, to find all of its lines; start time, to measure the latency
    request_id = uuid.uuid4().hex[:12]
    start = time.perf_counter()
    status = 500  # stays 500 if the endpoint raises
    try:
        response = await call_next(request)
        status = response.status_code
        # The ID also goes back to the client, so a failed request can be looked up in the logs
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        # finally runs even when the endpoint raises, so no request goes unlogged
        # The ALB checks /health every few seconds: log it only when it fails
        if not (request.url.path == "/health" and status == 200):
            logger.info(json.dumps({
                "time": datetime.now(UTC).isoformat(timespec="seconds"),
                "level": "ERROR" if status >= 500 else "INFO",
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": status,
                "latency_ms": round((time.perf_counter() - start) * 1000),
            }))

@app.get("/health")
def health_check():
    return {"status":"ok"}

@app.get("/")
def root():
    return {"message":"Runbook Assistant"}

@app.post("/ask")
def ask(request: AskRequest) -> AskResponse:
    try:
        chunks = retrieve(request.question, INDEX_DIR, INDEX_BUCKET)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Index not found. Call /ingest first")
    if not has_relevant_context(chunks):
        return AskResponse(answer="I don't know", sources=[])
    answer = generate_answer(build_prompt(request.question, chunks))
    sources = list(dict.fromkeys(chunk["source"] for chunk in chunks))
    return AskResponse(answer=answer, sources=sources)

@app.post("/ingest")
def ingest(request:IngestRequest) -> IngestResponse:
    try:
        chunks_count = ingest_documents(request.documents, DOCS_DIR, INDEX_DIR, INDEX_BUCKET)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Document not found")
    return IngestResponse(
        status="ok",
        documents_count=len(request.documents),
        chunks_count=chunks_count,
    )