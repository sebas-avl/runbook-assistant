import json

from fastapi.testclient import TestClient

from main import app
from test_index_store import FakeS3  # fake S3 in memory, for the bucket tests

client = TestClient(app) #creates an instance of TestClient that is connected to my real app

def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200  #succesful
    assert response.json() == {"status":"ok"}

def test_root():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"message":"Runbook Assistant"}

def test_ask(monkeypatch):
    fake_chunks = [{"text": "A Pod is the smallest unit.", "source": "pods.md", "score": 0.8}]
    # The fake takes the same 3 arguments as the real retrieve (question, index_dir, bucket)
    monkeypatch.setattr("main.retrieve", lambda question, index_dir, bucket: fake_chunks)
    monkeypatch.setattr("main.generate_answer", lambda prompt: "fake answer")
    response = client.post("/ask", json={"question": "what is a pod?"})
    assert response.status_code == 200
    assert response.json() == {"answer": "fake answer", "sources": ["pods.md"]}

def test_ingest(tmp_path, monkeypatch):
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "doc1.md").write_text("hello world " * 100, encoding="utf-8")
    monkeypatch.setattr("main.DOCS_DIR", str(docs_dir))
    monkeypatch.setattr("main.INDEX_DIR", str(tmp_path / "index"))
    monkeypatch.setattr("ingestion.embed_text", lambda text: [1.0, 0.0, 0.0])

    response = client.post("/ingest", json={"documents": ["doc1.md"]})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["documents_count"] == 1
    assert body["chunks_count"] > 0
    assert (tmp_path / "index" / "index.faiss").exists()

def test_ingest_document_not_found():
    response = client.post("/ingest", json={"documents": ["nope.md"]})
    assert response.status_code == 404

def test_ingest_rejects_path_traversal():
    response = client.post("/ingest", json={"documents": ["../README.md"]})
    assert response.status_code == 400

def test_ask_without_relevant_context(monkeypatch):
    fake_chunks = [{"text": "A Pod is the smallest unit.", "source": "pods.md", "score": 0.1}]
    # The fake takes the same 3 arguments as the real retrieve (question, index_dir, bucket)
    monkeypatch.setattr("main.retrieve", lambda question, index_dir, bucket: fake_chunks)
    
    # Trap: if /ask calls the text model, this makes the test fail.
    def fail_if_called(prompt):
        raise AssertionError("the text model must not be called")

    monkeypatch.setattr("main.generate_answer", fail_if_called)
    response = client.post("/ask", json={"question": "What is the best pizza recipe?"})
    assert response.status_code == 200
    assert response.json() == {"answer": "I don't know", "sources": []}

def test_ask_without_index(tmp_path, monkeypatch):
    monkeypatch.setattr("main.INDEX_DIR", str(tmp_path / "no-index"))
    response = client.post("/ask", json={"question": "What is a Pod?"})
    assert response.status_code == 404

def test_ask_rejects_missing_question():
    response = client.post("/ask", json={})
    assert response.status_code == 422

def test_ingest_rejects_empty_list():
    response = client.post("/ingest", json={"documents": []})
    assert response.status_code == 400

# With INDEX_BUCKET set (as in AWS), an empty bucket behaves like a missing index on disk
def test_ask_without_index_in_bucket(monkeypatch):
    monkeypatch.setattr("main.INDEX_BUCKET", "bucket")
    monkeypatch.setattr("index_store.get_client", lambda: FakeS3())
    response = client.post("/ask", json={"question": "What is a Pod?"})
    assert response.status_code == 404

# With INDEX_BUCKET set, /ingest uploads the 2 index files to the bucket instead of the disk
def test_ingest_uploads_to_bucket(tmp_path, monkeypatch):
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "doc1.md").write_text("hello world " * 100, encoding="utf-8")
    s3 = FakeS3()
    monkeypatch.setattr("main.DOCS_DIR", str(docs_dir))
    monkeypatch.setattr("main.INDEX_BUCKET", "bucket")
    monkeypatch.setattr("index_store.get_client", lambda: s3)
    monkeypatch.setattr("ingestion.embed_text", lambda text: [1.0, 0.0, 0.0])

    response = client.post("/ingest", json={"documents": ["doc1.md"]})

    assert response.status_code == 200
    assert set(s3.objects) == {"index/index.faiss", "index/metadata.json"}

# Every request writes one JSON line with its request ID, and the response carries that ID
def test_request_is_logged_as_json(caplog):
    caplog.set_level("INFO", logger="runbook")
    response = client.get("/")
    line = json.loads(caplog.records[-1].getMessage())
    assert line["path"] == "/"
    assert line["status"] == 200
    assert line["request_id"] == response.headers["X-Request-ID"]
    assert line["latency_ms"] >= 0

# Successful health checks are noise: the ALB sends one every few seconds
def test_successful_health_check_is_not_logged(caplog):
    caplog.set_level("INFO", logger="runbook")
    client.get("/health")
    assert caplog.records == []