"""Local-only offline workflow demonstration. Never use this entry point in production."""
# ruff: noqa: E402
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
os.environ.update(MEDRAG_VERSION='offline-verification-demo', GROQ_MODEL='offline-extract-v1', GROQ_JUDGE_MODEL='none', MEDRAG_ENV='development', MEDRAG_API_TOKEN='local-demo-only-not-a-production-secret',
                  GROQ_API_KEY='offline-no-provider-calls', EMBEDDING_WARMUP='false',
                  MEDRAG_DATA_DIR=str(ROOT / '.local' / 'offline-demo'),
                  MEDRAG_BENCHMARK_PATH=str(ROOT / 'benchmarks' / 'example.json'),
                  REQUESTS_PER_MINUTE='600')

import pandas as pd
import uvicorn
from app import eval_core, rag_core
from chromadb.api.types import EmbeddingFunction


class OfflineEmbedding(EmbeddingFunction):
    def __init__(self):
        pass

    @staticmethod
    def name():
        return 'offline-demo-hash-v1'

    def get_config(self):
        return {}

    def __call__(self, input):
        return [[float(b) / 255 for b in hashlib.sha256(t.encode()).digest()[:8]] for t in input]


def response(question, contexts):
    if not contexts:
        return '[OFFLINE DEMO] No evidence in the selected collection.'
    return '[OFFLINE DEMO — extracted text, not an LLM answer] ' + contexts[0]['text'] + ' [Source 1]'


async def stream(question, contexts):
    yield response(question, contexts)


rag_core.embedding_function = lambda: OfflineEmbedding()
rag_core.generate_grounded_response = response
rag_core.stream_grounded_response = stream
# Missing scores remain missing: demonstrate job/export mechanics without fabricated quality.
eval_core.evaluate_with_ragas = lambda runs: pd.DataFrame({m: [float('nan')] * len(runs) for m in eval_core.METRICS})
original_evaluation = eval_core.run_medrag_evaluation


def offline_evaluation(**kwargs):
    result = original_evaluation(**kwargs)
    path = kwargs['run_dir'] / 'manifest.json'
    manifest = json.loads(path.read_text())
    manifest.update(execution_mode='offline_verification', embedding='offline-demo-hash-v1',
                    generator_model='offline-extract-v1', judge_model='none',
                    note='Offline test overrides the configured embedding/LLM pipeline. Quality metrics are intentionally missing; not a research result.')
    eval_core.atomic_write(path, json.dumps(manifest, indent=2))
    return result


eval_core.run_medrag_evaluation = offline_evaluation
import main

app = main.app
app.title = 'MedRAG OFFLINE verification demo'
if __name__ == '__main__':
    uvicorn.run(app, host='127.0.0.1', port=8000)
