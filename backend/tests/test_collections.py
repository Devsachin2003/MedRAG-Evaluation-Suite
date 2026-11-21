import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from app import rag_core as rag
from app.collections import IngestionConfig
from fastapi import HTTPException
from fastapi.testclient import TestClient
from test_retrieval import OfflineEmbedding


@pytest.fixture
def scoped_store(settings, monkeypatch):
    monkeypatch.setattr(rag, "embedding_function", lambda: OfflineEmbedding())
    monkeypatch.setattr(rag, "_cached_indexes", {})
    rag.create_collection("alpha", IngestionConfig())
    rag.create_collection("beta", IngestionConfig(chunk_size=128, chunk_overlap=16))
    return rag


def test_scope_isolation_and_persisted_config(scoped_store):
    a = rag.ingest_document(b"Alpha private corpus evidence.", "a.txt", "alpha")
    rag.ingest_document(b"Beta separate evidence.", "b.txt", "beta")
    # Warming each cache must not affect the other collection, even at equal size.
    for scope in ("alpha", "beta", "alpha"):
        rows = rag.retrieve_context("evidence", collection_id=scope)
        assert len(rows) == 1
        assert rows[0]["collection_id"] == scope
        assert rows[0]["text"].startswith(scope.title())
    assert rag.retrieve_context("evidence") == []
    assert rag.list_documents("alpha")[0]["document_id"] == a["document_id"]
    assert rag.collection_info("beta")["config"]["chunk_size"] == 128
    assert {c["id"] for c in rag.list_collections()} == {"default", "alpha", "beta"}
    with pytest.raises(HTTPException) as exc:
        rag.create_collection("beta", IngestionConfig())
    assert exc.value.status_code == 409
    with pytest.raises(HTTPException) as exc:
        rag.retrieve_context("secret", collection_id="absent")
    assert exc.value.status_code == 404


def test_delete_replace_reingest_and_version(scoped_store):
    old = rag.ingest_document(b"Old removed evidence.", "old.txt", "alpha")
    rag.retrieve_context("Old", collection_id="alpha")
    version = rag.collection_info("alpha")["collection_version"]
    new = rag.ingest_document(b"New replacement evidence.", "new.txt", "alpha", old["document_id"])
    assert rag.collection_info("alpha")["collection_version"] != version
    assert len(rag.list_documents("alpha")) == 1
    assert rag.retrieve_context("Old", collection_id="alpha")[0]["text"] == "New replacement evidence."
    with pytest.raises(HTTPException) as exc:
        rag.delete_document("beta", new["document_id"])
    assert exc.value.status_code == 404
    rag.delete_document("alpha", new["document_id"])
    assert rag.retrieve_context("New", collection_id="alpha") == []
    again = rag.ingest_document(b"New replacement evidence.", "new.txt", "alpha")
    assert again["document_id"] == new["document_id"]
    assert again["chunks_stored"] == new["chunks_stored"]
    duplicate = rag.ingest_document(b"New replacement evidence.", "new.txt", "alpha", again["document_id"])
    assert duplicate["chunks_stored"] == 0
    assert len(rag.list_documents("alpha")) == 1


def test_failed_batch_rolls_back_and_preserves_prior_document(scoped_store, monkeypatch):
    old = rag.ingest_document(b"Original preserved evidence.", "old.txt", "beta")
    store = rag.collection("beta")
    original = store.upsert
    calls = 0

    def failing(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("indexing unavailable")
        return original(**kwargs)

    monkeypatch.setattr(rag, "collection", lambda *args: store)
    monkeypatch.setattr(store, "upsert", failing)
    with pytest.raises(RuntimeError, match="indexing unavailable"):
        rag.ingest_document(("long unique evidence " * 2000).encode(), "new.txt", "beta", old["document_id"])
    assert calls == 2
    assert [d["document_id"] for d in rag.list_documents("beta")] == [old["document_id"]]
    assert rag.retrieve_context("Original", collection_id="beta")[0]["text"] == "Original preserved evidence."


def test_concurrent_reingestion_deduplicates(scoped_store):
    barrier = threading.Barrier(2)

    def upload(_):
        barrier.wait(timeout=5)
        return rag.ingest_document(b"Concurrent same document.", "same.txt", "alpha")

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(upload, range(2)))
    assert sum(item["chunks_stored"] for item in outcomes) == 1


def test_collection_http_workflow(scoped_store, settings, monkeypatch):
    import main

    monkeypatch.setattr(main, "generate_grounded_response", lambda query, contexts: "mock answer")
    with TestClient(main.app) as client:
        assert client.get("/api/collections").status_code == 401
        client.headers["Authorization"] = f"Bearer {settings.api_token}"
        assert client.post("/api/collections", json={"id": "gamma"}).status_code == 201
        assert client.post("/api/collections", json={"id": "bad/name"}).status_code == 422
        assert client.post("/api/collections", json={"id": "invalid", "config": {"chunk_size": 64, "chunk_overlap": 64}}).status_code == 422
        upload = client.post("/api/collections/alpha/documents", files={"file": ("a.txt", b"Scoped evidence.")})
        assert upload.status_code == 200
        doc = upload.json()["document_id"]
        assert client.get("/api/collections/alpha/documents").json()["documents"][0]["document_id"] == doc
        chat = client.post("/chat", json={"query": "evidence", "collection_id": "alpha"})
        assert chat.status_code == 200
        assert chat.json()["sources"][0]["collection_id"] == "alpha"
        assert client.post("/chat", json={"query": "evidence", "collection_id": "beta"}).json()["sources"] == []
        assert client.post("/chat", json={"query": "evidence", "collection_id": "absent"}).status_code == 404
        assert client.put(f"/api/collections/alpha/documents/{doc}", files={"file": ("b.txt", b"Updated scoped evidence.")}).status_code == 200
        docs = client.get("/api/collections/alpha/documents").json()["documents"]
        assert len(docs) == 1 and docs[0]["document_id"] != doc
        assert client.delete(f"/api/collections/alpha/documents/{docs[0]['document_id']}").status_code == 200
        assert client.get("/api/collections/alpha/documents").json()["documents"] == []
        assert client.delete("/api/collections/alpha/documents/bad-id").status_code == 422


def test_default_legacy_data_preserved(scoped_store):
    store = rag.vector_client().create_collection("medrag_documents", embedding_function=OfflineEmbedding())
    store.upsert(ids=["legacy-chunk"], documents=["Legacy reference."], metadatas=[{
        "document_id": "a" * 64, "source": "legacy.txt", "chunk_index": 0}])
    assert rag.collection_info()["chunks"] == 1
    assert rag.retrieve_context("Legacy")[0]["chunk_id"] == "legacy-chunk"


def test_evaluation_records_and_uses_selected_collection(scoped_store, monkeypatch):
    import time

    import main
    import pandas as pd
    from app import eval_core
    from app.eval_core import METRICS

    rag.ingest_document(b"Only alpha evidence.", "alpha.txt", "alpha")
    rag.ingest_document(b"Only beta evidence.", "beta.txt", "beta")
    seen = []

    def generate(question, contexts):
        seen.extend(contexts)
        return "Deterministic fixture answer"

    monkeypatch.setattr(rag, "generate_grounded_response", generate)
    monkeypatch.setattr(eval_core, "evaluate_with_ragas", lambda runs: pd.DataFrame({m: [0.5] * len(runs) for m in METRICS}))
    from app.settings import get_settings

    with TestClient(main.app) as client:
        client.headers["Authorization"] = f"Bearer {get_settings().api_token}"
        response = client.post("/api/evaluation/run", json={"collection_id": "beta"})
        assert response.status_code == 202
        url = response.json()["status_url"]
        for _ in range(200):
            state = client.get(url).json()
            if state["status"] not in {"queued", "running"}:
                break
            time.sleep(0.01)
        assert state["status"] == "completed", state
        assert seen and all(row["collection_id"] == "beta" for row in seen)
        manifest = client.get(url + "/artifacts/manifest.json").json()
        assert manifest["collection"]["id"] == "beta"
        assert manifest["chunking"]["chunk_size"] == 128
        assert state["result"]["corpus_sha256"] == manifest["collection"]["collection_version"]


def test_configuration_tampering_is_rejected(scoped_store):
    store = rag.collection("alpha")
    store.modify(metadata={**store.metadata, "config_version": "wrong"})
    with pytest.raises(HTTPException, match="integrity"):
        rag.collection_info("alpha")
