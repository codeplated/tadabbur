"""Postgres with pgvector: the chunks table, and writing to it.

One row is one searchable text tied to one ayah. Today that is the English
translation of every ayah (source "sahih_international"). The source, lang
and part columns are there so that Urdu, other translations and tafsir (which
needs several parts per ayah) fit the same table later.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterable, Iterator, List

import psycopg2
from psycopg2.extras import RealDictCursor, execute_values

from .config import Settings

TABLE = "chunks"


@dataclass
class ChunkRow:
    source: str
    lang: str
    surah: int
    ayah: int
    part: int
    title: str
    surah_name: str
    slug: str
    content: str  # what is shown and given to the model
    search_text: str  # what is embedded and keyword-indexed
    content_hash: str
    embedding: List[float]

    @property
    def key(self) -> tuple[int, int, int]:
        return (self.surah, self.ayah, self.part)


class SchemaMismatchError(RuntimeError):
    """The chunks table was created for a different embedding size."""


def get_connection(settings: Settings):
    return psycopg2.connect(settings.pg_dsn, connect_timeout=5)


@contextmanager
def db_connection(settings: Settings) -> Iterator:
    """Open a connection and always close it again."""
    conn = get_connection(settings)
    try:
        yield conn
    finally:
        conn.close()


def _stored_embedding_dim(cur) -> int | None:
    """Vector size of the existing chunks table, or None if there is no table yet."""
    cur.execute(
        """
        SELECT a.atttypmod
        FROM pg_attribute a
        WHERE a.attrelid = to_regclass(%s) AND a.attname = 'embedding'
        """,
        (TABLE,),
    )
    row = cur.fetchone()
    return row[0] if row else None


def ensure_schema(conn, settings: Settings) -> None:
    dim = settings.embedding_dim
    with conn.cursor() as cur:
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")

        stored_dim = _stored_embedding_dim(cur)
        if stored_dim is not None and stored_dim != dim:
            conn.rollback()
            raise SchemaMismatchError(
                f"The chunks table stores {stored_dim}-dimensional vectors but EMBEDDING_DIM is {dim}. "
                "Fix EMBEDDING_DIM, or re-create the table with: "
                "python -m rag_pipeline.ingest_tadabbur --reset"
            )

        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {TABLE} (
                id SERIAL PRIMARY KEY,
                source TEXT NOT NULL,
                lang TEXT NOT NULL,
                surah INTEGER NOT NULL,
                ayah INTEGER NOT NULL,
                part INTEGER NOT NULL DEFAULT 0,
                title TEXT NOT NULL,
                surah_name TEXT NOT NULL,
                slug TEXT NOT NULL,
                content TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                embedding VECTOR({dim}) NOT NULL,
                content_tsv TSVECTOR NOT NULL,
                updated_at TIMESTAMPTZ DEFAULT NOW(),
                UNIQUE (source, surah, ayah, part)
            );
            """
        )
        # Keyword search index.
        cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{TABLE}_content_tsv ON {TABLE} USING GIN(content_tsv);")
        # Approximate nearest-neighbour index for vector search (cosine distance).
        cur.execute(
            f"CREATE INDEX IF NOT EXISTS idx_{TABLE}_embedding ON {TABLE} USING hnsw (embedding vector_cosine_ops);"
        )
    conn.commit()


def reset_schema(conn) -> None:
    """Drop the chunks table. Everything must be ingested again."""
    with conn.cursor() as cur:
        cur.execute(f"DROP TABLE IF EXISTS {TABLE};")
    conn.commit()


def existing_hashes(conn, source: str) -> dict[tuple[int, int, int], str]:
    """content_hash of every stored row of a source, by (surah, ayah, part)."""
    with conn.cursor() as cur:
        cur.execute(f"SELECT surah, ayah, part, content_hash FROM {TABLE} WHERE source = %s", (source,))
        return {(s, a, p): h for s, a, p, h in cur.fetchall()}


def upsert_chunks(conn, rows: Iterable[ChunkRow]) -> int:
    """Insert new rows and replace changed ones. Commits, so a long ingest keeps what it has done."""
    values = [
        (
            r.source,
            r.lang,
            r.surah,
            r.ayah,
            r.part,
            r.title,
            r.surah_name,
            r.slug,
            r.content,
            r.content_hash,
            "[" + ",".join(str(x) for x in r.embedding) + "]",
            r.search_text,
        )
        for r in rows
    ]
    if not values:
        return 0
    with conn.cursor() as cur:
        execute_values(
            cur,
            f"""
            INSERT INTO {TABLE} (
                source, lang, surah, ayah, part, title, surah_name, slug,
                content, content_hash, embedding, content_tsv
            )
            VALUES %s
            ON CONFLICT (source, surah, ayah, part) DO UPDATE SET
                lang = EXCLUDED.lang,
                title = EXCLUDED.title,
                surah_name = EXCLUDED.surah_name,
                slug = EXCLUDED.slug,
                content = EXCLUDED.content,
                content_hash = EXCLUDED.content_hash,
                embedding = EXCLUDED.embedding,
                content_tsv = EXCLUDED.content_tsv,
                updated_at = NOW()
            """,
            values,
            template="(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::vector, to_tsvector('english', %s))",
        )
    conn.commit()
    return len(values)


def delete_missing(conn, source: str, keep: set[tuple[int, int, int]]) -> int:
    """Delete the rows of a source that are no longer in the corpus. Returns how many."""
    gone = [key for key in existing_hashes(conn, source) if key not in keep]
    if not gone:
        return 0
    with conn.cursor() as cur:
        cur.executemany(
            f"DELETE FROM {TABLE} WHERE source = %s AND surah = %s AND ayah = %s AND part = %s",
            [(source, *key) for key in gone],
        )
    conn.commit()
    return len(gone)


def corpus_stats(conn) -> List[dict]:
    """One row per source: how many chunks and surahs are stored."""
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT to_regclass(%s) IS NOT NULL AS exists", (TABLE,))
        if not cur.fetchone()["exists"]:
            return []
        cur.execute(
            f"""
            SELECT source, lang, COUNT(*) AS chunks, COUNT(DISTINCT surah) AS surahs
            FROM {TABLE}
            GROUP BY source, lang
            ORDER BY source
            """
        )
        return [dict(r) for r in cur.fetchall()]
