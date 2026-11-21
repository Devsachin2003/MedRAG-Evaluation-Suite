"""Private, authenticated single-instance MedRAG API."""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import time
import uuid
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from app.collections import CollectionCreate, CollectionId, DocumentId
from app.eval_core import atomic_write, load_benchmark, query_local_pipeline, run_medrag_evaluation
from app.jobs import JobStore
from app.rag_core import (
    collection_count,
    collection_info,
    create_collection,
    delete_document,
    generate_grounded_response,
    ingest_document,
    list_collections,
    list_documents,
    retrieve_context,
    stream_grounded_response,
    warmup_embedding_model,
)
from app.settings import get_settings
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.formparsers import MultiPartException

logger = logging.getLogger("medrag")


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=8000)
    collection_id: CollectionId = "default"


class LegacyChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class LegacyChatRequest(BaseModel):
    collection_id: CollectionId = "default"
    messages: list[LegacyChatMessage] = Field(min_length=1, max_length=50)


class EvaluationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    collection_id: CollectionId = "default"


class BodyTooLarge(MultiPartException):
    pass


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = get_settings().max_upload_bytes + 256 * 1024
        used = 0
        exceeded = False
        error_sent = False

        async def limited_receive():
            nonlocal used, exceeded
            message = await receive()
            used += len(message.get("body", b""))
            if used > limit:
                exceeded = True
                raise BodyTooLarge("Request body exceeds limit")
            return message

        async def limited_send(message):
            nonlocal error_sent
            # Framework parsers may translate body exceptions into HTTP 400.
            # Preserve 413 and let multipart parsing clean up temporary files.
            if exceeded:
                if not error_sent:
                    error_sent = True
                    await JSONResponse({"detail": "Request body exceeds limit"}, status_code=413)(
                        scope, receive, send
                    )
                return
            await send(message)

        try:
            await self.app(scope, limited_receive, limited_send)
        except BodyTooLarge:
            await limited_send({"type": "http.response.start"})


@asynccontextmanager
async def lifespan(application: FastAPI):
    settings = get_settings()
    application.state.jobs = JobStore(settings.data_dir)
    application.state.ready = False
    application.state.capacity = asyncio.Semaphore(4)
    application.state.request_times = deque()
    try:
        if settings.warmup:
            try:
                await warmup_embedding_model()
                application.state.ready = True
            except Exception as exc:
                logger.error("embedding_startup_failed type=%s", type(exc).__name__)
        yield
    finally:
        await asyncio.to_thread(application.state.jobs.close)


app = FastAPI(title="MedRAG API", version="0.3.0", lifespan=lifespan)
app.add_middleware(BodyLimit)


@app.middleware("http")
async def access_control(request: Request, call_next):
    started = time.monotonic()
    request_id = uuid.uuid4().hex
    settings = get_settings()
    public = request.url.path in {"/health", "/ready", "/version"}
    if not public and request.method != "OPTIONS":
        expected = f"Bearer {settings.api_token}"
        supplied = request.headers.get("authorization", "")
        if settings.api_token and not hmac.compare_digest(supplied.encode(), expected.encode()):
            return JSONResponse(
                {"detail": "Authentication required"},
                401,
                headers={"WWW-Authenticate": "Bearer", "X-Request-ID": request_id},
            )
        times = request.app.state.request_times
        now = time.monotonic()
        while times and times[0] < now - 60:
            times.popleft()
        if len(times) >= settings.requests_per_minute:
            return JSONResponse({"detail": "Request rate limit exceeded"}, 429, headers={"Retry-After": "60"})
        times.append(now)
    length = request.headers.get("content-length")
    if length:
        try:
            if int(length) > settings.max_upload_bytes + 256 * 1024:
                return JSONResponse({"detail": "Request body exceeds limit"}, 413)
        except ValueError:
            return JSONResponse({"detail": "Invalid content length"}, 400)
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.error("request_failed request_id=%s type=%s", request_id, type(exc).__name__)
        response = JSONResponse({"detail": "Internal server error", "request_id": request_id}, 500)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    # No query strings, filenames, clinical content, model output or provider errors.
    route = request.scope.get("route")
    logger.info(
        "request id=%s method=%s route=%s status=%d duration_ms=%.1f",
        request_id,
        request.method,
        getattr(route, "path", "unmatched"),
        response.status_code,
        (time.monotonic() - started) * 1000,
    )
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["X-Request-ID"],
)


@asynccontextmanager
async def admission(request: Request):
    try:
        await asyncio.wait_for(request.app.state.capacity.acquire(), timeout=0.05)
    except TimeoutError:
        raise HTTPException(429, "Service is busy; retry shortly", headers={"Retry-After": "5"})
    try:
        yield
    finally:
        request.app.state.capacity.release()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready(request: Request):
    ready = request.app.state.ready and bool(get_settings().groq_api_key)
    return JSONResponse({"status": "ready" if ready else "not_ready"}, 200 if ready else 503)


@app.get("/version")
def version():
    import os

    return {"version": os.getenv("MEDRAG_VERSION", app.version)}


@app.post("/chat")
async def chat(body: ChatRequest, request: Request):
    query = body.query.strip()
    if not query:
        raise HTTPException(400, "query required")
    async with admission(request):
        contexts = await asyncio.to_thread(retrieve_context, query, collection_id=body.collection_id)
        response = await asyncio.to_thread(generate_grounded_response, query, contexts)
    return {"response": response, "sources": contexts}


async def _ingest(file: UploadFile, request: Request, pdf_only: bool, collection_id="default", replace_id=None):
    try:
        filename = file.filename or ""
        if not filename or len(filename) > 200 or any(c in filename for c in ("/", "\\", "\x00", "\r", "\n")):
            raise HTTPException(400, "A simple filename without path components is required")
        allowed = {".pdf"} if pdf_only else {".pdf", ".txt", ".md", ".text"}
        if Path(filename).suffix.lower() not in allowed:
            raise HTTPException(415, "Supported formats: PDF and UTF-8 text")
        raw = await file.read(get_settings().max_upload_bytes + 1)
        if len(raw) > get_settings().max_upload_bytes:
            raise HTTPException(413, "File exceeds upload limit")
        if not raw:
            raise HTTPException(400, "Empty file")
        async with admission(request):
            try:
                return await asyncio.to_thread(ingest_document, raw, filename, collection_id, replace_id)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
    finally:
        await file.close()


@app.post("/ingest")
async def ingest(request: Request, file: UploadFile = File(...)):
    return await _ingest(file, request, True)


@app.post("/api/ingest/upload")
async def ingest_compat(request: Request, file: UploadFile = File(...)):
    return await _ingest(file, request, False)


@app.post("/api/chat/stream")
async def chat_stream(body: LegacyChatRequest, request: Request):
    user_messages = [m.content.strip() for m in body.messages if m.role == "user" and m.content.strip()]
    if not user_messages:
        raise HTTPException(400, "A nonempty user message is required")
    query = user_messages[-1]
    if not get_settings().groq_api_key:
        raise HTTPException(503, "Generation provider is not configured")
    # Acquire before sending response headers so overload remains an HTTP error.
    slot = admission(request)
    await slot.__aenter__()
    try:
        contexts = await asyncio.to_thread(retrieve_context, query, collection_id=body.collection_id)
    except BaseException:
        await slot.__aexit__(None, None, None)
        raise

    def event(payload):
        return f"data: {json.dumps(payload, allow_nan=False)}\n\n"

    async def stream():
        try:
            yield event({"type": "sources", "sources": contexts})
            async with asyncio.timeout(get_settings().request_timeout + 10):
                async for token in stream_grounded_response(query, contexts):
                    if await request.is_disconnected():
                        return
                    yield event({"type": "token", "token": token})
            yield event({"type": "done"})
        except Exception as exc:
            logger.warning("stream_failed type=%s", type(exc).__name__)
            yield event({"type": "error", "message": "Generation interrupted; please retry"})
        finally:
            await slot.__aexit__(None, None, None)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def fingerprint(collection_id="default"):
    return collection_info(collection_id)["collection_version"]


@app.get("/api/collections")
def collections_list():
    return {"collections": list_collections()}


@app.post("/api/collections", status_code=201)
def collections_create(body: CollectionCreate):
    return create_collection(body.id, body.config)


@app.get("/api/collections/{collection_id}")
def collections_get(collection_id: CollectionId):
    return collection_info(collection_id)


@app.get("/api/collections/{collection_id}/documents")
def documents_list(collection_id: CollectionId):
    return {"documents": list_documents(collection_id)}


@app.post("/api/collections/{collection_id}/documents")
async def documents_upload(collection_id: CollectionId, request: Request, file: UploadFile = File(...)):
    return await _ingest(file, request, False, collection_id)


@app.put("/api/collections/{collection_id}/documents/{document_id}")
async def documents_replace(collection_id: CollectionId, document_id: DocumentId,
                            request: Request, file: UploadFile = File(...)):
    return await _ingest(file, request, False, collection_id, document_id)


@app.delete("/api/collections/{collection_id}/documents/{document_id}")
def documents_delete(collection_id: CollectionId, document_id: DocumentId):
    return delete_document(collection_id, document_id)


@app.post("/api/evaluation/run", status_code=202)
async def run_evaluation(request: Request, body: EvaluationRequest | None = None):
    if not get_settings().groq_api_key:
        raise HTTPException(503, "Evaluation provider is not configured")
    try:
        benchmark = load_benchmark()
    except (ValueError, OSError) as exc:
        raise HTTPException(503, "Configure a valid, reviewed benchmark on the server") from exc
    collection_id = (body or EvaluationRequest()).collection_id
    if not await asyncio.to_thread(collection_count, collection_id):
        raise HTTPException(409, "Index the benchmark source corpus before evaluation")

    def work(run_dir):
        before = fingerprint(collection_id)
        scope = collection_info(collection_id)
        result = run_medrag_evaluation(
            question_runner=lambda question: query_local_pipeline(question, collection_id),
            run_dir=run_dir, benchmark=benchmark, collection_metadata=scope
        )
        if before != fingerprint(collection_id):
            raise RuntimeError("Corpus changed during evaluation; retry with a stable corpus")
        result["corpus_sha256"] = before
        result["collection_id"] = collection_id
        atomic_write(run_dir / "results.json", json.dumps(result, indent=2, allow_nan=False))
        return result

    try:
        job_id = request.app.state.jobs.submit(work)
    except RuntimeError as exc:
        raise HTTPException(409, "An evaluation is already active") from exc
    return {"run_id": job_id, "status": "queued", "status_url": f"/api/evaluation/runs/{job_id}"}


@app.get("/api/evaluation/runs/{run_id}")
def get_run(run_id: str, request: Request):
    result = request.app.state.jobs.get(run_id)
    if result is None:
        raise HTTPException(404, "Run not found")
    return result


@app.get("/api/evaluation/runs/{run_id}/artifacts/{artifact}")
def artifact(
    run_id: str, artifact: Literal["results.csv", "results.json", "manifest.json"], request: Request
):
    result = request.app.state.jobs.get(run_id)
    if result is None or result["status"] not in {"completed", "partial"}:
        raise HTTPException(404, "Completed artifact not found")
    # IDs originate in our database, never in user-supplied filesystem paths.
    path = get_settings().data_dir / "runs" / result["run_id"] / artifact
    if not path.is_file():
        raise HTTPException(404, "Artifact not found")
    return FileResponse(path, filename=f"{run_id}-{artifact}")
