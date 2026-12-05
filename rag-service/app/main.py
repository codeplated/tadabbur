"""FastAPI app: ask a question about the Quran, get an answer with cited ayaat.

Run from the rag-service folder with PYTHONPATH=src (see the Makefile):
    uvicorn app.main:app --host 127.0.0.1 --port 8000

There is no upload here, unlike myRAG: the corpus is the Tadabbur content
folder and is loaded with `python -m rag_pipeline.ingest_tadabbur`.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Iterator, Literal

import psycopg2
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from rag_pipeline.config import get_settings
from rag_pipeline.db_pgvector import SchemaMismatchError, corpus_stats, db_connection
from rag_pipeline.embeddings_ollama import EmbeddingError
from rag_pipeline.llm import LLMError
from rag_pipeline.query import run_query, stream_query

logger = logging.getLogger("tadabbur_rag.api")

app = FastAPI(
    title="Tadabbur RAG",
    version="0.1.0",
    description="Questions about the Quran in English, answered from the ayaat with exact citations.",
)

_APP_DIR = Path(__file__).resolve().parent
_TEMPLATES = _APP_DIR / "templates"
app.mount("/static", StaticFiles(directory=_APP_DIR / "static"), name="static")


class QueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    mode: Literal["hybrid", "vector", "keyword"] | None = None


class QueryResponse(BaseModel):
    answer: str
    sources: list[dict]
    timings: dict[str, float] = {}


def _user_message(exc: Exception) -> tuple[int, str]:
    """Translate an internal error into a status code and a message that is safe to show."""
    if isinstance(exc, LLMError):
        return 502, str(exc)
    if isinstance(exc, (EmbeddingError, SchemaMismatchError)):
        return 503, str(exc)
    if isinstance(exc, psycopg2.OperationalError):
        return 503, "The database is not reachable. Is the tadabbur-rag-db container running?"
    if isinstance(exc, psycopg2.errors.UndefinedTable):
        return 409, "The ayaat have not been loaded yet. Run: make ingest"
    logger.exception("Unexpected error")
    return 500, "Something went wrong while handling the request."


@app.exception_handler(LLMError)
@app.exception_handler(EmbeddingError)
@app.exception_handler(SchemaMismatchError)
@app.exception_handler(psycopg2.OperationalError)
@app.exception_handler(psycopg2.errors.UndefinedTable)
def handle_known_error(_request: Request, exc: Exception) -> JSONResponse:
    """Known failures get a clear message. Anything else stays a plain 500 without details."""
    status, message = _user_message(exc)
    return JSONResponse(status_code=status, content={"detail": message})


@app.get("/", response_class=HTMLResponse)
def index():
    return FileResponse(_TEMPLATES / "index.html", media_type="text/html")


@app.get("/health")
def health():
    """Report whether the database answers, and which model is configured."""
    settings = get_settings()
    database = "ok"
    try:
        with db_connection(settings) as conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
    except psycopg2.Error:
        database = "unreachable"
    return {
        "status": "ok" if database == "ok" else "degraded",
        "database": database,
        "llm_provider": settings.llm_provider,
        "llm_model": settings.active_llm_model,
        "embedding_model": settings.embedding_model,
        "search_mode": settings.search_mode,
        "rerank_mode": settings.rerank_mode,
        "site_url": settings.site_url,
    }


@app.get("/corpus")
def corpus():
    """What has been loaded: chunks and surahs per source."""
    with db_connection(get_settings()) as conn:
        return {"sources": corpus_stats(conn)}


@app.post("/query", response_model=QueryResponse)
def query_endpoint(body: QueryRequest):
    out = run_query(get_settings(), body.query, mode=body.mode)
    return QueryResponse(answer=out["answer"], sources=out["sources"], timings=out["timings"])


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@app.post("/query/stream")
def query_stream_endpoint(body: QueryRequest):
    """Same as /query, but sends the answer as server-sent events while it is written."""

    def events() -> Iterator[str]:
        try:
            for event in stream_query(get_settings(), body.query, mode=body.mode):
                yield _sse(event)
        except Exception as exc:  # noqa: BLE001 - the stream has started, so report the error in-band
            _status, message = _user_message(exc)
            yield _sse({"type": "error", "message": message})

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
