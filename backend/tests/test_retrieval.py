import hashlib
from concurrent.futures import ThreadPoolExecutor

import chromadb
import pytest
from app import rag_core
from chromadb.api.types import EmbeddingFunction


class OfflineEmbedding(EmbeddingFunction):
    def __init__(self):
        pass

    @staticmethod
    def name():
        return "test-offline"

    def get_config(self):
        return {}

    def __call__(self, input):
        return [[float(b) / 255 for b in hashlib.sha256(text.encode()).digest()[:8]] for text in input]


@pytest.fixture
def store(tmp_path, monkeypatch):
    client = chromadb.PersistentClient(path=str(tmp_path / "chroma"))
    collection = client.get_or_create_collection("test-documents", embedding_function=OfflineEmbedding())
    monkeypatch.setattr(rag_core, "collection", lambda *args: collection)
    monkeypatch.setattr(rag_core, "_cached_indexes", {})
    return collection


def test_real_chroma_idempotency_and_hybrid_retrieval(store):
    first = rag_core.ingest_document(b"Cedar retains artifacts for fourteen days.", "policy.txt")
    second = rag_core.ingest_document(b"Cedar retains artifacts for fourteen days.", "policy.txt")
    assert first["chunks_stored"] == 1
    assert second["chunks_stored"] == 0
    assert store.count() == 1
    contexts = rag_core.retrieve_context("Cedar artifacts")
    assert contexts[0]["source"] == "policy.txt"
    assert contexts[0]["chunk_id"]
    assert rag_core._cached_indexes
    rag_core.ingest_document(b"Backup verification happens every Friday.", "backup.txt")
    assert not rag_core._cached_indexes
    assert len(rag_core.retrieve_context("backup")) == 2


def test_concurrent_duplicate_uploads(store):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(lambda _: rag_core.ingest_document(b"One concurrent document.", "one.txt"), range(2))
        )
    assert sum(r["chunks_stored"] for r in results) == 1
    assert store.count() == 1


def test_capacity_and_read_validation(store, settings):
    settings.max_collection_chunks = 1
    rag_core.ingest_document(b"first document", "one.txt")
    with pytest.raises(Exception) as caught:
        rag_core.ingest_document(b"second document", "two.txt")
    assert caught.value.status_code == 413
    with pytest.raises(ValueError, match="UTF-8"):
        rag_core.read_upload(b"\xff\xfe", "bad.txt")


def test_empty_context_never_invokes_llm(monkeypatch):
    monkeypatch.setattr(
        rag_core, "model_client", lambda: pytest.fail("Should abstain without calling provider")
    )
    assert rag_core.generate_grounded_response("question", []) == rag_core.ABSTENTION
