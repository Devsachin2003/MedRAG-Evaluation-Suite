# MedRAG EvalOps implementation plan

Audit date: 2026-11-20. Scope: existing uncommitted `fix/production-workflow`
checkout based on af37385; current remote has not been refreshed in this phase.
Do not discard earlier hardening changes. No commits or pushes authorized.

## Initial audit

| Component | Implementation / evidence | Risk | Required action | Priority |
|---|---|---|---|---|
| Startup | backend/main.py canonical API; app/main.py lacked app export | Legacy startup fails | Restore alias and regression test (fixed) | P0 |
| Upload | signature, byte/page/text bounds in rag_core; BodyLimit in main | Parser translated chunked oversize to 400; parser previously ran in API process | Preserve 413 and isolate parser (fixed); verify Linux resource ceilings in container | P0 |
| Access | settings.py production token check; main.py constant-time bearer comparison | Shared token grants all assets; no user/project ACL | Keep explicit private-team scope; add project ownership before separate users | P1 |
| Retrieval | rag_core.py Chroma + BM25 weighted reciprocal-rank fusion | One mutable corpus, fixed parameters, no document deletion/version isolation | Add collection snapshots and scoped identifiers | P1 |
| Evaluation | eval_core.py validated benchmark, manifests, RAGAS adapter | Only three judge metrics; no ranked relevance labels, budgets, paired comparisons | Versioned datasets/configs and deterministic retrieval metrics | P1 |
| Jobs | jobs.py SQLite, one worker, process lock | Crash marks jobs failed; no resume, cancellation or retry | Checkpointed case processing and idempotent submission | P1 |
| Frontend | ingestion, chat, evaluation; 4 utility tests, build passes | ESLint 9 incompatible config; no component workflow coverage | Flat config (fixed); component/API integration tests | P1 |
| Dependencies | pinned Python and npm lockfiles; pip check passes | Previous advisory findings need fresh scan; RAGAS deprecations | Re-audit and document actionable exposure | P1 |
| Deployment | non-root containers, local-only proxy, volume, CI definition | Docker daemon unavailable; live CI/deployment unverified | Build/run container stack, exercise restart/restore | P2 |
| Research | synthetic example benchmark only | No measured research comparisons | Controlled experiments with reviewed reference evidence | P1 |

## Ordered delivery plan

| Phase | Deliverable | Dependencies | Acceptance criteria | Complexity |
|---|---|---|---|---|
| 1 foundation (in progress) | startup, body-limit fixes, test commands, audit | existing app | regression tests and lint/build pass; risks disclosed | Small |
| 2 ingestion | collections, document lifecycle, versioned configs, parser isolation | foundation | deletion/reingestion and cross-collection isolation tests | Large |
| 3 experiments | versioned datasets/configurations, metrics adapters, budgets | stable collections | per-case evidence, compatible metric inputs, replayable manifests | Large |
| 4 execution | persisted progress, retries, cancellation, deduplication | experiment schema | crash/restart, timeout, duplicate/concurrent-write tests | Large |
| 5 comparison/safety | paired metrics, bootstrap intervals, configurable gates, review labels | persisted cases | deterministic comparison fixtures and explicit uncertainty | Medium |
| 6 product | project/dataset/experiment/review/report UI | scoped API | component tests and complete local demo | Large |
| 7 operations | telemetry, backups, CI and Docker verification | stable schema/jobs | measured restart/restore; container build and smoke pass | Medium |
| 8 research/release | experiments A–E and limitations | all above | actual measurements; no fabricated provider/clinical claims | Large |

Next: collection lifecycle and immutable collection/configuration identities; verify Linux parser ceilings once Docker is available.
No paid provider runs without an agreed budget. No new infrastructure until necessary.
