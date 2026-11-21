# Collection ingestion and retrieval

All routes below require the configured team bearer token. Collections isolate
retrieval corpora; they do **not** create separate user permissions. Every team
token holder can access every collection. Single-process deployment is required.

## UI workflow
1. Set the team token and click **Refresh collections and documents**.
2. Select an existing collection or create one with a lowercase ID and chunk settings.
3. Upload using Document Ingestion; refresh to inspect the document list.
4. Chat and evaluation use the selected collection. Change collections to clear
   displayed chat/results; already submitted jobs continue on the server.
5. Replace a file using its document row, or explicitly delete it.

## API

| Method / path | Behavior |
|---|---|
| GET /api/collections | List collection configuration, chunk count and content version |
| POST /api/collections | Create with `{ "id": "references", "config": { "chunk_size": 900, "chunk_overlap": 120 } }` |
| GET /api/collections/{id} | Inspect configuration and content fingerprint |
| GET /api/collections/{id}/documents | List content IDs, original filenames and chunk counts |
| POST /api/collections/{id}/documents | Multipart `file`; idempotent same-content ingestion |
| PUT /api/collections/{id}/documents/{document_id} | Multipart replacement; old chunks removed after new indexing succeeds |
| DELETE /api/collections/{id}/documents/{document_id} | Remove document's chunks and invalidate retrieval cache |
| POST /chat | `{ "query": "...", "collection_id": "references" }` |
| POST /api/chat/stream | Existing messages body plus `collection_id` |
| POST /api/evaluation/run | `{ "collection_id": "references" }`; server benchmark still applies |

Omitted collection IDs use `default`. Existing `/ingest` and `/api/ingest/upload`
remain default-only compatibility routes. Unknown collections return 404;
invalid IDs return 422. Creating an existing collection returns 409. There is
no configuration-update endpoint: create another collection for new chunking.

## Identity and consistency
- `document_id`: SHA-256 of original uploaded bytes. Same filename with different
  bytes is a new document unless the explicit replacement endpoint is used.
- Re-uploading identical bytes deduplicates; the first indexed filename remains
  the source label. Filenames are metadata, never storage paths.
- Chunk IDs preserve the existing content/index hash algorithm; identify sources
  with `(collection_id, chunk_id)`, since IDs may recur across collections.
- `config_version`: hash of immutable validated splitter/embedding configuration.
- `collection_version`: hash of collection ID, configuration version and sorted
  chunk IDs. This detects content changes; it is **not an archived snapshot**.
- Each collection has its own Chroma namespace and BM25 cache keyed by Chroma UUID.
- In-process reads/mutations share a lock. Failed indexing attempts roll back newly
  written IDs; replacement retains old chunks until new indexing succeeds.
- Replacement currently needs enough temporary chunk capacity for both versions.
- Chroma operations across batches are not crash-atomic. A forced process kill or
  storage failure during rollback/deletion can leave partial state. Persistent
  operation journaling and startup reconciliation remain required before claiming
  crash-safe ingestion. No original uploaded bytes are retained.
- Existing `medrag_documents` becomes the default without moving/deleting vectors.
  Legacy collections without metadata are interpreted using the original 900/120
  settings. Any out-of-band changes must be reconciled before relying on provenance.

## Evaluation evidence
The API pins the collection selection for a job, records collection configuration
and content fingerprint in `manifest.json`, and checks the fingerprint after the
run. This detects net content changes, not all possible concurrent mutation
histories (e.g. change then restore). Immutable snapshots are a future phase.
Custom collection selection does not prove the server benchmark matches that corpus;
use the benchmark's actual source documents. Dataset/collection binding is pending.

## Verified
`python -m pytest backend/tests/test_collections.py -q` covers real embedded Chroma
with deterministic offline embeddings: isolation, cache separation, replacement,
deletion/re-ingestion, concurrent deduplication, failed-batch rollback, config
integrity, legacy data, HTTP workflow and selected-collection evaluation manifests.
Provider quality and browser interaction were not validated by these tests.
