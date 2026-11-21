"""SQLite run states plus one in-process worker for a private single-instance service.

Interrupted jobs are explicitly failed on restart, never silently claimed complete.
Scale-out requires an external queue and shared store, not more uvicorn workers.
"""

import json
import sqlite3
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from filelock import FileLock


class JobStore:
    def __init__(self, data_dir: Path):
        data_dir.mkdir(parents=True, exist_ok=True)
        self.process_lock = FileLock(str(data_dir / "service.lock"))
        self.process_lock.acquire(timeout=0)
        self.path = data_dir / "jobs.sqlite3"
        self.data_dir = data_dir
        self.lock = threading.Lock()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="medrag-eval")
        with self.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, status TEXT, created REAL, result TEXT, error TEXT)"
            )
            db.execute(
                "UPDATE jobs SET status='failed', error='Process restarted before evaluation completed' WHERE status IN ('queued','running')"
            )

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def get(self, job_id):
        with self.connect() as db:
            row = db.execute(
                "SELECT id,status,created,result,error FROM jobs WHERE id=?", (job_id,)
            ).fetchone()
        if row is None:
            return None
        return {
            "run_id": row[0],
            "status": row[1],
            "created_at": row[2],
            "result": json.loads(row[3]) if row[3] else None,
            "error": row[4],
        }

    def submit(self, function):
        with self.lock, self.connect() as db:
            if db.execute("SELECT 1 FROM jobs WHERE status IN ('queued','running')").fetchone():
                raise RuntimeError("An evaluation is already active")
            job_id = uuid.uuid4().hex
            db.execute("INSERT INTO jobs VALUES (?,?,?,?,?)", (job_id, "queued", time.time(), None, None))
        self.executor.submit(self._run, job_id, function)
        return job_id

    def _run(self, job_id, function):
        with self.connect() as db:
            db.execute("UPDATE jobs SET status='running' WHERE id=?", (job_id,))
        try:
            result = function(self.data_dir / "runs" / job_id)
            status, payload, error = result["status"], json.dumps(result, allow_nan=False), None
        except Exception as exc:
            # Exception messages can contain provider credentials or document excerpts.
            status, payload, error = (
                "failed",
                None,
                f"Evaluation failed ({type(exc).__name__}); check configuration and provider availability",
            )
        with self.connect() as db:
            db.execute(
                "UPDATE jobs SET status=?, result=?, error=? WHERE id=?", (status, payload, error, job_id)
            )

    def close(self):
        self.executor.shutdown(wait=True, cancel_futures=False)
        self.process_lock.release()
