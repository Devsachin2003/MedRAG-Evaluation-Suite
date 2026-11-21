"""Submit the server's configured benchmark and poll its durable evaluation job."""

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
import httpx
from app.settings import get_settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", default=os.getenv("MEDRAG_API_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--wait-seconds", type=int, default=1800)
    args = parser.parse_args()
    headers = {"Authorization": f"Bearer {get_settings().api_token}"}
    with httpx.Client(base_url=args.api_url.rstrip("/"), headers=headers, timeout=30) as client:
        response = client.post("/api/evaluation/run", json={})
        response.raise_for_status()
        job = response.json()
        print(f"Run {job['run_id']} submitted; results remain on the server")
        deadline = time.monotonic() + args.wait_seconds
        while time.monotonic() < deadline:
            response = client.get(job["status_url"])
            response.raise_for_status()
            state = response.json()
            if state["status"] not in {"queued", "running"}:
                print(json.dumps(state, indent=2, allow_nan=False))
                return 0 if state["status"] == "completed" else 1
            time.sleep(3)
        print(f"Polling timed out; server run {job['run_id']} may still be active", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
