# Live execution verification

## Execution mode and access
Local UI: http://127.0.0.1:5173/ . API: http://127.0.0.1:8000/ .
Team token for this disposable demo only: `local-demo-only-not-a-production-secret`.
Use **Use token**, then **Refresh collections and documents**. The default collection
contains the repository's public synthetic example corpus. Ask about its retention
policy, or run evaluation. Extracted replies are explicitly labeled OFFLINE DEMO.
Evaluation intentionally returns partial results with null quality scores.

No Groq calls, paid judge calls, real patient data or user's production vectors were used.
Deterministic hash embeddings do not establish semantic retrieval quality.
`/ready` returns 503 because production embedding/provider readiness was not checked.
The UI banner and manifest mark offline execution. Do not use the demo entry point in production.

## Reproduce
From repository root, with installed dependencies:

```sh
.venv/bin/python scripts/demo_server.py
```

In another terminal (Node >=22.12):

```sh
VITE_OFFLINE_DEMO=true npm --prefix frontend run dev -- --host 127.0.0.1 --strictPort
```

Then:

```sh
.venv/bin/python scripts/verify_live.py
```

The verifier refuses a server without `offline-verification-demo` in `/version`.
It creates disposable collections in `.local/offline-demo`; it never points to the
normal data directory. Stop servers with Ctrl-C. A nonzero verifier exit is failure.

## Results
- 29 assertions passed against running HTTP servers through the Vite proxy.
- Checked auth rejection, configuration validation/immutability, uploads, dedup,
  traversal filenames, invalid PDF/type, scoped SSE sources and completion,
  empty-corpus isolation, background evaluation, missing metric coverage, manifests,
  CSV export, artifact allowlist, replacement, cross-collection delete rejection,
  deletion, proxy health/readiness/version and legacy chat authentication.
- Graceful backend restart retained a previous evaluation and default documents.
- Backend suite: 47 passed. Frontend suite: 4 passed. Ruff, ESLint, TypeScript
  and production frontend build passed.
- Safari visibly rendered the frontend. Continued UI interaction was blocked by
  concurrent user navigation; upload dialogs/button workflows were verified via
  HTTP, not completed browser automation. In-app browser attachment timed out.

Evidence: [HTTP results](verification/live-offline.json),
[dependency findings](verification/dependency-findings.json).

## Issues found and remaining
| Priority | Finding | Status / implication |
|---|---|---|
| P1 | Vite omitted /ready, /version, /chat and /ingest proxies | Fixed shared route pattern; live readiness/version/auth assertions pass |
| P1 | Demo manifests could imply real embeddings/LLM quality | Fixed execution-mode/model overrides; null judge scores retained |
| P1 | Python scan reports 9 entries, 6 distinct advisories across ChromaDB, diskcache and RAGAS | No patched version listed by scanner; unresolved dependency review blocks a clean security release |
| P2 | npm reports 7 moderate and 2 low, no high/critical advisories | Development/build dependency findings remain; no automatic fix listed |
| P1 | Multi-batch vector writes are not crash-atomic | Graceful restart passes; forced-kill write recovery still requires journaling/reconciliation |
| P1 | Collection fingerprint is not immutable evidence snapshot | Concurrent mutation/restore can evade before/after fingerprint check; snapshot/version binding needed |
| P1 | Shared token has no per-user ACL | Appropriate only for explicitly trusted private team; all members can access all collections |
| P1 | Jobs lack resume/cancel/retry and per-case recovery | Restart marks interrupted work failed; no exactly-once claim |
| P1 | Live provider and model download paths not exercised | Paid-provider budget and configured credentials needed for actual LLM verification |
| P2 | Docker daemon unavailable | Container startup, Linux parser limits, backups/restore and hosted deployment unverified |

Advisory exposure assessment (not a fix or blanket exemption): Chroma advisories
refer to standalone HTTP server/tenant permissions; this app uses embedded Chroma
without exposing those routes or arbitrary embedding settings. The RAGAS advisory
concerns multimodal URL/file processing; the adapter uses text-only metrics.
Diskcache risk requires attacker write access to a deserialized cache. Review these
assumptions whenever deployment/dependencies change. No suppressions added to CI.
This targeted run does not establish that every vulnerability or failure mode is absent.
