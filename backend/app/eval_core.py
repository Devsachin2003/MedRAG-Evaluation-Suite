"""Versioned benchmark evaluation. No invented references or silent score defaults."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import time
import uuid
from importlib.metadata import version
from pathlib import Path
from typing import Any, Callable

import httpx
from pydantic import BaseModel, ConfigDict, Field

from .settings import get_settings

METRICS = ("context_precision", "faithfulness", "answer_relevancy")


class BenchmarkCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100)
    question: str = Field(min_length=1, max_length=8000)
    reference: str = Field(min_length=1, max_length=16000)
    reference_source: str = Field(min_length=1, max_length=2000)


class Benchmark(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    scope: str = Field(min_length=1)
    reviewed_by: str = Field(min_length=1)
    cases: list[BenchmarkCase] = Field(min_length=1, max_length=100)


def load_benchmark(path: Path | None = None) -> Benchmark:
    path = path or get_settings().benchmark_path
    if path is None:
        raise ValueError("Configure MEDRAG_BENCHMARK_PATH with a reviewed reference benchmark")
    if path.stat().st_size > 2_000_000:
        raise ValueError("Benchmark exceeds 2 MB limit")
    benchmark = Benchmark.model_validate_json(path.read_text())
    if len({case.id for case in benchmark.cases}) != len(benchmark.cases):
        raise ValueError("Benchmark case IDs must be unique")
    if any(
        not field.strip()
        for case in benchmark.cases
        for field in (case.id, case.question, case.reference, case.reference_source)
    ):
        raise ValueError("Benchmark case fields must not be blank")
    return benchmark


def query_chat_api(api_url: str, question: str) -> dict:
    headers = {}
    if get_settings().api_token:
        headers["Authorization"] = f"Bearer {get_settings().api_token}"
    with httpx.Client(timeout=get_settings().request_timeout + 30) as client:
        response = client.post(f"{api_url.rstrip('/')}/chat", json={"query": question}, headers=headers)
        response.raise_for_status()
    payload = response.json()
    return {
        "answer": payload["response"],
        "sources": payload["sources"],
        "retrieved_contexts": [source["text"] for source in payload["sources"]],
    }


def query_local_pipeline(question: str, collection_id="default") -> dict:
    from .rag_core import generate_grounded_response, retrieve_context

    contexts = retrieve_context(question, collection_id=collection_id)
    return {
        "answer": generate_grounded_response(question, contexts),
        "sources": contexts,
        "retrieved_contexts": [context["text"] for context in contexts],
    }


def evaluate_with_ragas(runs: list[dict]):
    # Heavy optional scoring imports are deferred: health/chat do not import ragas.
    from datasets import Dataset
    from langchain_core.embeddings import Embeddings
    from ragas import evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import AnswerRelevancy, ContextPrecision, Faithfulness
    from ragas.run_config import RunConfig

    from .rag_core import embedding_function, model_client

    class LocalEmbeddings(Embeddings):
        def embed_documents(self, texts):
            return [list(map(float, row)) for row in embedding_function()(texts)]

        def embed_query(self, text):
            return self.embed_documents([text])[0]

    dataset = Dataset.from_list(
        [
            {
                "question": r["question"],
                "answer": r["generated_answer"],
                "contexts": r["retrieved_contexts"],
                "ground_truth": r["ground_truth"],
            }
            for r in runs
        ]
    )
    result = evaluate(
        dataset,
        metrics=[ContextPrecision(), Faithfulness(), AnswerRelevancy()],
        llm=LangchainLLMWrapper(model_client(judge=True)),
        embeddings=LangchainEmbeddingsWrapper(LocalEmbeddings()),
        run_config=RunConfig(timeout=get_settings().request_timeout, max_retries=1, max_workers=2),
        show_progress=False,
        raise_exceptions=False,
    )
    return result.to_pandas()


def summarize(runs: list[dict], scores) -> tuple[list[dict], dict, dict]:
    if len(runs) != len(scores):
        raise ValueError("Scorer returned a different number of rows than benchmark cases")
    if any(metric not in scores.columns for metric in METRICS):
        raise ValueError("Scorer omitted required metrics")
    cases = []
    for i, run in enumerate(runs):
        case = dict(run)
        for metric in METRICS:
            try:
                value = float(scores.iloc[i][metric])
            except (TypeError, ValueError):
                value = math.nan
            case[metric] = value if math.isfinite(value) and 0 <= value <= 1 else None
        case["status"] = "complete" if all(case[m] is not None for m in METRICS) else "partial"
        cases.append(case)
    coverage = {metric: sum(case[metric] is not None for case in cases) for metric in METRICS}
    summary = {
        metric: (
            sum(case[metric] for case in cases if case[metric] is not None) / coverage[metric]
            if coverage[metric]
            else None
        )
        for metric in METRICS
    }
    return cases, summary, coverage


def atomic_write(path: Path, text: str):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text)
    os.replace(temporary, path)


def export_csv(cases: list[dict], path: Path):
    buffer = io.StringIO()
    columns = [
        "case_id",
        "question",
        "ground_truth",
        "reference_source",
        "generated_answer",
        "retrieved_contexts",
        "sources",
        "latency_ms",
        "status",
        *METRICS,
    ]
    writer = csv.DictWriter(buffer, fieldnames=columns)
    writer.writeheader()
    for case in cases:
        row = {}
        for key in columns:
            value = case.get(key)
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
                value = "'" + value  # spreadsheet formula injection protection
            row[key] = value
        writer.writerow(row)
    atomic_write(path, buffer.getvalue())


def run_medrag_evaluation(
    *, question_runner: Callable, run_dir: Path, benchmark: Benchmark | None = None,
    collection_metadata: dict | None = None
) -> dict[str, Any]:
    benchmark = benchmark or load_benchmark()
    if run_dir.exists():
        raise FileExistsError("Evaluation run directory already exists")
    run_dir.mkdir(parents=True)
    from .rag_core import _build_messages

    settings = get_settings()
    manifest = {
        "run_id": run_dir.name,
        "benchmark": benchmark.model_dump(),
        "benchmark_sha256": hashlib.sha256(benchmark.model_dump_json().encode()).hexdigest(),
        "generator_model": settings.groq_model,
        "judge_model": settings.judge_model,
        "embedding": "Chroma DefaultEmbeddingFunction/all-MiniLM-L6-v2",
        "retrieval": {"k": 6, "vector_weight": 0.7, "bm25_weight": 0.3, "rrf_constant": 60},
        "chunking": (collection_metadata or {}).get("config", {"chunk_size": 900, "chunk_overlap": 120}),
        "collection": collection_metadata,
        "prompt_sha256": hashlib.sha256(str(_build_messages("", [])).encode()).hexdigest(),
        "versions": {name: version(name) for name in ("ragas", "chromadb", "langchain-groq")},
        "revision": os.getenv("MEDRAG_VERSION", "unversioned"),
        "note": "Judge estimates are not clinical validation. Repeated hosted LLM runs may differ.",
    }
    atomic_write(run_dir / "manifest.json", json.dumps(manifest, indent=2))
    runs = []
    for case in benchmark.cases:
        started = time.monotonic()
        result = question_runner(case.question)
        runs.append(
            {
                "case_id": case.id,
                "question": case.question,
                "ground_truth": case.reference,
                "reference_source": case.reference_source,
                "generated_answer": result["answer"],
                "retrieved_contexts": result["retrieved_contexts"],
                "sources": result["sources"],
                "latency_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )
        atomic_write(run_dir / "responses.json", json.dumps(runs, indent=2, allow_nan=False))
    cases, summary, coverage = summarize(runs, evaluate_with_ragas(runs))
    result = {
        "run_id": run_dir.name,
        "status": "completed" if all(c["status"] == "complete" for c in cases) else "partial",
        "summary": summary,
        "coverage": coverage,
        "total_cases": len(cases),
        "cases": cases,
        "benchmark_scope": benchmark.scope,
    }
    atomic_write(run_dir / "results.json", json.dumps(result, indent=2, allow_nan=False))
    export_csv(cases, run_dir / "results.csv")
    return result


def new_run_dir() -> Path:
    return get_settings().data_dir / "runs" / uuid.uuid4().hex
