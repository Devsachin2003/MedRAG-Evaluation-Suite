# Progress — 2026-11-20

## Scope and state
Existing working tree: `fix/production-workflow`, based on af37385. Earlier
uncommitted hardening edits preserved. No commits, pushes, paid calls or deployment.
This phase establishes a local baseline; it does not claim the full master prompt
is implemented or that the current remote matches this working tree.

## Completed this phase
- Audited configuration, startup, API, upload/retrieval/evaluation, persistence,
  frontend manifests, test coverage, CI and container definitions.
- Restored `app.main:app` as the canonical application's compatibility alias.
- Added failing regressions for legacy startup and oversized requests without
  Content-Length, then fixed them. Multipart failure cleanup is retained.
- Migrated frontend ESLint 9 configuration while retaining TypeScript overrides.
- Moved PDF parsing into a credential-free child with timeout; Linux CPU/address
  space limits configured. Added real generated-PDF fixture tests and mocked timeout test.
- Added implementation plan, architecture, decisions, and this progress record.

## Validation
From repository root:
- `.venv/bin/python -m pytest -q --disable-warnings`: 39 passed (13 deprecation warnings).
- `.venv/bin/ruff check backend evaluate_rag.py`: passed.
- `.venv/bin/python -m pip check`: no broken requirements.
- `npm --prefix frontend run lint`: passed.
- `npm --prefix frontend test`: 4 passed (2 files).
- `npm --prefix frontend run build`: TypeScript and production bundle passed.
- `git diff --check`: passed.
Node runtime: bundled Node 24; dependency installation was not needed in this phase.
Tests use deterministic embeddings and mocked provider/judge responses. No
paid provider quality, token/cost or clinical safety result was measured.

## Outstanding defects / verification gaps
- One shared mutable corpus and team token: no project ownership or collection version isolation.
- PDF worker has no filesystem/network sandbox; Linux limits not executed on this macOS host.
- Jobs cannot resume/retry/cancel; restarted work is marked failed, not recovered.
- No paired comparisons, review UI, deterministic ranking metrics or research benchmark results.
- RAGAS legacy API deprecation warnings; fresh vulnerability audit still required.
- Four frontend utility tests do not constitute component/end-to-end workflow coverage.
- Docker daemon unavailable (`docker info` failed); builds, backups/restore and live CI unverified.
- README still contains older architecture/setup claims; reconcile after the next architecture step.

## Next
Implement scoped collections and immutable ingestion configuration identities,
with re-ingestion/deletion consistency and cross-collection isolation tests.
Then add persisted experiment configurations and versioned dataset contracts.

## Collection phase — 2026-11-20
Completed: immutable ingestion settings with hashes, collection content fingerprints,
scoped Chroma/BM25 retrieval, document list/delete/replace, rollback on indexing
exceptions, selected-collection chat/evaluation, and frontend collection controls.
Existing default collection and API routes are preserved.

Files: backend/app/collections.py, rag_core.py, eval_core.py, backend/main.py,
backend/tests/test_collections.py plus compatibility fixture updates;
frontend/src/components/Collections.tsx, App.tsx, Chat.tsx, DocumentIngestion.tsx,
EvalDashboard.tsx; docs/COLLECTIONS.md.

Validation: `.venv/bin/python -m pytest -q --disable-warnings` -> **47 passed**,
35 dependency/test-embedding warnings. Ruff, frontend lint, TypeScript/build,
frontend tests (**4 passed**) and `git diff --check` passed. Eight new tests use
real temporary Chroma stores and offline embeddings; evaluation judge/generator
are mocked. No paid calls or changes to the user's persistent document data.

Remaining: no per-user authorization, archived immutable corpus snapshots, or
crash-atomic multi-batch ingestion. UI compiles but browser interactions are not
verified. Docker/provider deployment remains unverified. See COLLECTIONS.md for
replacement capacity, legacy metadata and benchmark-binding limitations.
Next: persist versioned datasets and experiment configurations, explicitly binding
benchmarks to collection versions; plan operation journal/snapshots for recovery.

## Live execution verification
Running isolated local offline servers demonstrated 29 HTTP checks plus graceful
restart persistence. Fixed missing Vite API proxies and labeled demo execution in
UI/manifests. Added scripts/demo_server.py and scripts/verify_live.py, evidence and
LIVE_VERIFICATION.md. Backend 47 and frontend 4 tests, lint and build pass.
Dependency audits remain non-clean (see verification/dependency-findings.json).
Browser render confirmed; interaction blocked by concurrent user navigation.
No paid calls, production data modifications, commits or pushes. Servers left
running on loopback for user inspection. Production/provider verification pending.
