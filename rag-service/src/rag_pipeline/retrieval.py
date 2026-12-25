"""Retrieval: vector search (pgvector) and keyword search (Postgres full-text), merged with RRF."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

from psycopg2.extras import RealDictCursor

from .config import SEARCH_MODES, Settings
from .corpus import fold_accents
from .db_pgvector import TABLE, db_connection
from .embeddings_ollama import embed_query


@dataclass
class RetrievedChunk:
    id: int
    surah: int
    ayah: int
    title: str  # "Al-Baqarah 2:255"
    surah_name: str
    slug: str
    content: str

    @property
    def ref(self) -> str:
        return f"{self.surah}:{self.ayah}"

    def to_source(self, site_url: str) -> dict:
        """What the page shows for a source: the reference, the ayah's text and a link to its page."""
        return {
            "ref": self.ref,
            "title": self.title,
            "surah_name": self.surah_name,
            "url": f"{site_url}/{self.slug}",
            "text": self.content,
        }


_COLUMNS = "id, surah, ayah, title, surah_name, slug, content"


def _row_to_chunk(row: dict) -> RetrievedChunk:
    return RetrievedChunk(
        id=row["id"],
        surah=row["surah"],
        ayah=row["ayah"],
        title=row["title"],
        surah_name=row["surah_name"],
        slug=row["slug"],
        content=row.get("content") or "",
    )


def _embedding_to_vector_str(embedding: List[float]) -> str:
    return "[" + ",".join(str(x) for x in embedding) + "]"


def dense_search(conn, settings: Settings, query_embedding: List[float], top_k: int) -> List[RetrievedChunk]:
    """Vector search: the chunks whose embeddings are closest to the query embedding."""
    vec_str = _embedding_to_vector_str(query_embedding)
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        # The HNSW index returns at most ef_search rows, so it must not be below top_k.
        cur.execute(f"SET LOCAL hnsw.ef_search = {min(max(int(top_k), 40), 1000)}")
        cur.execute(
            f"""
            SELECT {_COLUMNS}
            FROM {TABLE}
            ORDER BY embedding <=> %s::vector
            LIMIT %s
            """,
            (vec_str, top_k),
        )
        rows = cur.fetchall()
    return [_row_to_chunk(dict(r)) for r in rows]


def sparse_search(conn, settings: Settings, query: str, top_k: int) -> List[RetrievedChunk]:
    """Keyword search with Postgres full-text search.

    plainto_tsquery joins the query words with AND, so a normal question would
    only match chunks that contain every word. The words are joined with OR
    instead and ts_rank puts the chunks that match the most words first.
    """
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            f"""
            WITH q AS (
                SELECT replace(plainto_tsquery('english', %s)::text, '&', '|')::tsquery AS tsq
            )
            SELECT {_COLUMNS}
            FROM {TABLE}, q
            WHERE content_tsv @@ q.tsq
            ORDER BY ts_rank(content_tsv, q.tsq, 1) DESC, id
            LIMIT %s
            """,
            (query, top_k),
        )
        rows = cur.fetchall()
    return [_row_to_chunk(dict(r)) for r in rows]


def rrf_merge(
    dense: List[RetrievedChunk],
    sparse: List[RetrievedChunk],
    k: int = 60,
    sparse_weight: float = 1.0,
) -> List[RetrievedChunk]:
    """Reciprocal Rank Fusion. Returns merged list sorted by RRF score (desc).

    A chunk scores 1 / (k + rank) in each list it appears in. Chunks found by
    both searches rise to the top without having to compare the two different
    score scales. sparse_weight scales the keyword list: below 1.0 a keyword
    hit counts less than a vector hit at the same rank.
    """
    scores: dict[int, float] = {}
    id_to_chunk: dict[int, RetrievedChunk] = {}

    for ranked, weight in ((dense, 1.0), (sparse, sparse_weight)):
        for rank, c in enumerate(ranked):
            scores[c.id] = scores.get(c.id, 0.0) + weight / (k + rank + 1)
            id_to_chunk[c.id] = c

    sorted_ids = sorted(scores.keys(), key=lambda i: scores[i], reverse=True)
    return [id_to_chunk[i] for i in sorted_ids]


def retrieve(settings: Settings, query: str, mode: str | None = None) -> List[RetrievedChunk]:
    """Return the top RETRIEVAL_TOP_K chunks for a query.

    mode is "hybrid" (default from SEARCH_MODE), "vector" or "keyword".
    """
    mode = mode or settings.search_mode
    if mode not in SEARCH_MODES:
        raise ValueError(f"Unknown search mode '{mode}'. Use one of {', '.join(SEARCH_MODES)}.")
    top_k = settings.retrieval_top_k
    query = fold_accents(query)  # the searched text is folded the same way

    dense: List[RetrievedChunk] = []
    sparse: List[RetrievedChunk] = []
    query_embedding = embed_query(settings, query) if mode in ("hybrid", "vector") else None

    with db_connection(settings) as conn:
        if query_embedding is not None:
            dense = dense_search(conn, settings, query_embedding, top_k=top_k)
        if mode in ("hybrid", "keyword"):
            sparse = sparse_search(conn, settings, query, top_k=top_k)

    if mode == "vector":
        return dense
    if mode == "keyword":
        return sparse
    return rrf_merge(dense, sparse, sparse_weight=settings.keyword_weight)[:top_k]


def hybrid_retrieve(settings: Settings, query: str) -> List[RetrievedChunk]:
    """Vector plus keyword search, merged with RRF."""
    return retrieve(settings, query, mode="hybrid")
