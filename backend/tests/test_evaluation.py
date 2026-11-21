import json
import threading

import pandas as pd
import pytest
from app.eval_core import METRICS, export_csv, load_benchmark, run_medrag_evaluation, summarize
from app.jobs import JobStore
from app.settings import Settings


def test_production_fails_closed():
    with pytest.raises(ValueError, match="MEDRAG_API_TOKEN"):
        Settings(environment="production")
    with pytest.raises(ValueError, match="wildcards"):
        Settings(cors_origins=["*"])


def test_null_and_nan_scores_are_not_zero():
    cases, summary, coverage = summarize(
        [{"case_id": "one"}, {"case_id": "two"}], pd.DataFrame({m: [float("nan"), 0.8] for m in METRICS})
    )
    assert cases[0]["faithfulness"] is None
    assert summary["faithfulness"] == 0.8
    assert coverage["faithfulness"] == 1
    json.dumps(cases, allow_nan=False)


def test_scoring_alignment_and_required_columns():
    with pytest.raises(ValueError, match="number of rows"):
        summarize([{}], pd.DataFrame({m: [] for m in METRICS}))
    with pytest.raises(ValueError, match="omitted"):
        summarize([{}], pd.DataFrame({"unrecognized": [1]}))


def test_duplicate_benchmark_ids_rejected(tmp_path):
    benchmark = load_benchmark().model_dump()
    benchmark["cases"][1]["id"] = benchmark["cases"][0]["id"]
    path = tmp_path / "benchmark.json"
    path.write_text(json.dumps(benchmark))
    with pytest.raises(ValueError, match="unique"):
        load_benchmark(path)


def test_artifact_manifest_and_no_overwrite(tmp_path, monkeypatch):
    import app.eval_core as core

    monkeypatch.setattr(
        core, "evaluate_with_ragas", lambda runs: pd.DataFrame({m: [0.5] * len(runs) for m in METRICS})
    )

    def runner(question):
        return {"answer": "fixture answer", "sources": [], "retrieved_contexts": []}

    directory = tmp_path / "run"
    result = run_medrag_evaluation(question_runner=runner, run_dir=directory)
    assert result["status"] == "completed"
    assert (directory / "manifest.json").exists()
    assert result["total_cases"] == 3
    with pytest.raises(FileExistsError):
        run_medrag_evaluation(question_runner=runner, run_dir=directory)


def test_csv_formula_neutralized(tmp_path):
    path = tmp_path / "results.csv"
    export_csv([{"case_id": "id", "question": '=HYPERLINK("evil")'}], path)
    assert "'=HYPERLINK" in path.read_text()


def test_job_exclusivity_and_restart(tmp_path):
    store = JobStore(tmp_path)
    started, release = threading.Event(), threading.Event()

    def slow(path):
        started.set()
        release.wait(timeout=5)
        return {"status": "completed"}

    try:
        job_id = store.submit(slow)
        assert started.wait(timeout=2)
        with pytest.raises(RuntimeError, match="already active"):
            store.submit(slow)
    finally:
        release.set()
        store.close()
    assert store.get(job_id)["status"] == "completed"
    with store.connect() as db:
        db.execute("INSERT INTO jobs VALUES ('interrupted', 'running', 0, NULL, NULL)")
    restarted = JobStore(tmp_path)
    try:
        assert restarted.get("interrupted")["status"] == "failed"
        assert restarted.get(job_id)["status"] == "completed"
    finally:
        restarted.close()


def test_second_process_store_rejected(tmp_path):
    from filelock import Timeout

    first = JobStore(tmp_path)
    try:
        with pytest.raises(Timeout):
            JobStore(tmp_path)
    finally:
        first.close()


def test_ragas_adapter_uses_real_dependency_contract(monkeypatch):
    import ragas
    from app.eval_core import evaluate_with_ragas

    def fake_evaluate(dataset, **kwargs):
        assert dataset[0]["ground_truth"] == "reference"
        assert len(kwargs["metrics"]) == 3
        assert kwargs["run_config"].max_workers == 2

        class Result:
            def to_pandas(self):
                return pd.DataFrame({m: [1.0] for m in METRICS})

        return Result()

    monkeypatch.setattr(ragas, "evaluate", fake_evaluate)
    scores = evaluate_with_ragas(
        [
            {
                "question": "fixture question",
                "generated_answer": "answer",
                "ground_truth": "reference",
                "retrieved_contexts": ["reference"],
            }
        ]
    )
    assert scores["faithfulness"][0] == 1.0
