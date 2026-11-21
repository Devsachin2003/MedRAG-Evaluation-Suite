import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from app.settings import get_settings


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("MEDRAG_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MEDRAG_API_TOKEN", "test-token-" + "x" * 32)
    monkeypatch.setenv("GROQ_API_KEY", "fake-key-never-used")
    monkeypatch.setenv("EMBEDDING_WARMUP", "false")
    monkeypatch.setenv(
        "MEDRAG_BENCHMARK_PATH", str(Path(__file__).resolve().parents[2] / "benchmarks/example.json")
    )
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()
