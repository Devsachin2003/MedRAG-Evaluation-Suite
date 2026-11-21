import json
import time

import main as api
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(settings, monkeypatch):
    monkeypatch.setattr(api, "retrieve_context", lambda query, **kwargs: [])
    monkeypatch.setattr(api, "collection_count", lambda *args: 1)
    monkeypatch.setattr(api, "fingerprint", lambda *args: "corpus-hash")
    monkeypatch.setattr(api, "collection_info", lambda *args: {"id": "default", "collection_version": "corpus-hash"})
    with TestClient(api.app) as client:
        client.headers["Authorization"] = f"Bearer {settings.api_token}"
        yield client


def test_health_and_readiness(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").status_code == 503  # warmup is deliberately disabled


def test_auth_before_processing(client):
    response = client.post("/chat", json={"query": "question"}, headers={"Authorization": "Bearer wrong"})
    assert response.status_code == 401
    assert "X-Request-ID" in response.headers


def test_empty_corpus_abstains_without_provider(client):
    response = client.post("/chat", json={"query": "what is in the corpus?"})
    assert response.status_code == 200
    assert "sufficient indexed context" in response.json()["response"]


@pytest.mark.parametrize("query", ["", "   ", "x" * 8001])
def test_invalid_query(client, query):
    assert client.post("/chat", json={"query": query}).status_code in (400, 422)


@pytest.mark.parametrize(
    "name,content,status",
    [("bad.exe", b"x", 415), ("../bad.txt", b"x", 400), ("empty.txt", b"", 400), ("x.pdf", b"not pdf", 400)],
)
def test_upload_validation(client, name, content, status):
    assert client.post("/api/ingest/upload", files={"file": (name, content)}).status_code == status


def test_bounded_upload(client, settings):
    settings.max_upload_bytes = 1024
    response = client.post("/api/ingest/upload", files={"file": ("x.txt", b"x" * 1025)})
    assert response.status_code == 413
    response = client.post("/api/ingest/upload", content=b"x" * (1024 + 256 * 1024 + 1))
    assert response.status_code == 413


def test_cors_and_private_log_content(client, caplog):
    with caplog.at_level("INFO", logger="medrag"):
        response = client.post(
            "/chat", json={"query": "private clinical phrase"}, headers={"Origin": "http://localhost:5173"}
        )
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "private clinical phrase" not in caplog.text
    response = client.options(
        "/chat", headers={"Origin": "https://unapproved.example", "Access-Control-Request-Method": "POST"}
    )
    assert "access-control-allow-origin" not in response.headers


def test_stream_error_is_explicit(client, monkeypatch):
    async def broken(*args):
        yield "partial answer"
        raise RuntimeError("private provider details")

    monkeypatch.setattr(api, "stream_grounded_response", broken)
    response = client.post("/api/chat/stream", json={"messages": [{"role": "user", "content": "test"}]})
    assert response.status_code == 200
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert events[-1]["type"] == "error"
    assert not any(e["type"] == "done" for e in events)
    assert "private provider details" not in response.text


def test_client_cannot_select_output_path(client):
    assert client.post("/api/evaluation/run", json={"output_csv": "/tmp/overwrite"}).status_code == 422


def test_evaluation_job_and_download(client, monkeypatch):
    def fake(*, question_runner, run_dir, benchmark, collection_metadata):
        run_dir.mkdir(parents=True)
        (run_dir / "results.csv").write_text("case_id,faithfulness\nfixture,1\n")
        return {"status": "completed", "summary": {}, "cases": []}

    monkeypatch.setattr(api, "run_medrag_evaluation", fake)
    response = client.post("/api/evaluation/run", json={})
    assert response.status_code == 202
    job = response.json()
    for _ in range(100):
        state = client.get(job["status_url"]).json()
        if state["status"] not in ("queued", "running"):
            break
        time.sleep(0.01)
    assert state["status"] == "completed"
    assert state["result"]["corpus_sha256"] == "corpus-hash"
    assert client.get(job["status_url"] + "/artifacts/results.csv").status_code == 200
    assert client.get(job["status_url"] + "/artifacts/secret.env").status_code == 422


def test_missing_benchmark_and_unknown_run(client, settings):
    settings.benchmark_path = None
    assert client.post("/api/evaluation/run", json={}).status_code == 503
    assert client.get("/api/evaluation/runs/unknown").status_code == 404


def test_rate_limit(client, settings):
    settings.requests_per_minute = 1
    assert client.post("/chat", json={"query": "one"}).status_code == 200
    assert client.post("/chat", json={"query": "two"}).status_code == 429


def test_legacy_entrypoint_exports_same_app():
    from app.main import app

    assert app is api.app


@pytest.mark.parametrize("path,content_type", [("/chat", "application/json"), ("/api/ingest/upload", "multipart/form-data; boundary=boundary")])
def test_chunked_body_limit(client, settings, monkeypatch, path, content_type):
    settings.max_upload_bytes = 1024
    called = []
    monkeypatch.setattr(api, "ingest_document", lambda *args: called.append(args))

    def chunks():
        if "multipart" in content_type:
            yield b'--boundary\r\nContent-Disposition: form-data; name="file"; filename="x.txt"\r\n\r\n'
        else:
            yield b'{"query":"'
        for _ in range(270):
            yield b"x" * 1024
        yield b'\r\n--boundary--\r\n' if "multipart" in content_type else b'"}'

    response = client.post(path, content=chunks(), headers={"Content-Type": content_type})
    assert "content-length" not in response.request.headers
    assert response.status_code == 413
    assert called == []
