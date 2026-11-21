# Decisions

- 2026-11-20: Preserve earlier uncommitted hardening work and current React/FastAPI
  architecture. Audit the actual local baseline before adding infrastructure.
- Keep the user's private portfolio/team deployment scope. A shared token does
  not provide per-user authorization. Never describe it as multi-tenant isolation.
- Restore the legacy API entry point as an alias to the canonical app; avoid
  a second app instance with divergent middleware or routes.
- Body-limit exceptions derive from Starlette's multipart exception so partial
  uploads are cleaned up. Middleware preserves HTTP 413 even when a framework
  parser converts the exception into 400. Add no-Content-Length regression tests.
- Migrate existing ESLint rules to flat configuration, retaining TypeScript's
  recommended core overrides; type checking remains part of `npm run build`.
- Keep locked RAGAS adapter while tests pass; record deprecations rather than
  silently replacing judge semantics. Paid integration remains unverified.
- No PostgreSQL/Redis introduction in the first corrective phase. Design schema,
  ownership and recovery requirements before that migration.
- PDF extraction now runs via the existing Python interpreter in isolated mode,
  with a minimal environment, no provider credentials, bounded input, and a
  wall-clock timeout. Linux adds RLIMIT_AS, RLIMIT_CPU and disabled core dumps.
  This contains parser resource exhaustion; it is not an OS sandbox against a
  parser code-execution vulnerability. macOS/Windows memory ceilings are not claimed.

- Collection phase: use separate Chroma namespaces and UUID-keyed lexical caches.
  Keep the original default namespace and chunk IDs to preserve existing vectors.
- Store immutable validated ingestion configuration in collection metadata. Different
  settings require a new collection. Content version is a fingerprint, not a snapshot.
- Explicit document replacement avoids guessing that identical filenames imply the
  same document. Index new chunks before removing old ones; rollback exceptions.
- Preserve shared-team authentication; corpus isolation must not be confused with
  user authorization. No new database service is needed for this phase.
