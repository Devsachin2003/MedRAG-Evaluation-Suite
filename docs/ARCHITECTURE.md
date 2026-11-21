# Architecture

Current deployment is a private shared-team modular monolith, not multi-tenant.

```mermaid
flowchart LR
  Browser[React UI] --> Proxy[Nginx]
  Proxy --> API[FastAPI / bearer token]
  API --> RAG[Ingestion / hybrid retrieval / Groq]
  RAG --> Chroma[Embedded Chroma]
  API --> Jobs[One evaluation worker]
  Jobs --> SQL[SQLite job state]
  Jobs --> Artifacts[Local manifests / responses / CSV]
  Jobs --> Judge[RAGAS / Groq judge]
```

Canonical entry point: `cd backend && uvicorn main:app`; `app.main:app` is an alias.
One service process owns the database via a file lock. Interrupted jobs become
failed on restart; they are not resumed. Authentication uses one shared bearer
token. All authorized team members share access to independently scoped collections.
Each collection has immutable ingestion settings and a mutable content fingerprint.
These are not archived snapshots. Legacy routes target the default collection.
Local volumes hold vectors, jobs and result artifacts. Original uploads are not retained.

Target evolution: scoped projects and immutable collection/dataset versions,
explicit experiment configuration, checkpointed per-case jobs, comparison/review
services. Keep modules inside this application. PostgreSQL is preferred once
transactional ownership/versioning and migration requirements are designed;
Redis is not required merely for a single bounded worker.

Unverified: live provider calls, default embedding model download, Docker build,
production deployment, restore behavior. Prompt separation is a mitigation,
not proof of prompt-injection resistance. Medical quality is not validated.
