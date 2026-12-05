"""Load the Tadabbur ayaat into the database.

    python -m rag_pipeline.ingest_tadabbur           # add new and changed ayaat, drop removed ones
    python -m rag_pipeline.ingest_tadabbur --reset   # drop the table and embed everything again

Running it twice does nothing the second time: each row stores a hash of the
text it was embedded from and of the embedding model, and only rows whose hash
changed are embedded again. After the generator rewrites the content, a run
only pays for what actually changed.
"""
from __future__ import annotations

import argparse
import hashlib
import logging
import time
from dataclasses import dataclass
from typing import List

from .config import Settings, get_settings
from .corpus import SOURCE_EN, Ayah, load_ayaat, text_for_search
from .db_pgvector import (
    ChunkRow,
    db_connection,
    delete_missing,
    ensure_schema,
    existing_hashes,
    reset_schema,
    upsert_chunks,
)
from .embeddings_ollama import embed_texts

logger = logging.getLogger(__name__)

# Ayaat embedded and written per round trip. Each round is committed.
WRITE_BATCH = 256


@dataclass
class IngestReport:
    ayaat: int
    embedded: int
    unchanged: int
    deleted: int
    seconds: float


def content_hash(settings: Settings, search_text: str) -> str:
    """Changes when the text or the embedding model changes, so either means a new embedding."""
    return hashlib.sha256(f"{settings.embedding_model}\n{search_text}".encode()).hexdigest()


def _key(ayah: Ayah) -> tuple[int, int, int]:
    return (ayah.surah, ayah.ayah, 0)


def ingest(settings: Settings, reset: bool = False) -> IngestReport:
    start = time.perf_counter()
    ayaat = load_ayaat(settings.content_dir)
    logger.info("Read %d ayaat from %s", len(ayaat), settings.content_dir)

    with db_connection(settings) as conn:
        if reset:
            reset_schema(conn)
        ensure_schema(conn, settings)
        stored = existing_hashes(conn, SOURCE_EN)

        todo: List[tuple[Ayah, str, str]] = []
        for ayah in ayaat:
            search_text = text_for_search(ayah)
            digest = content_hash(settings, search_text)
            if stored.get(_key(ayah)) != digest:
                todo.append((ayah, search_text, digest))
        logger.info("%d ayaat to embed, %d unchanged", len(todo), len(ayaat) - len(todo))

        for i in range(0, len(todo), WRITE_BATCH):
            batch = todo[i : i + WRITE_BATCH]
            vectors = embed_texts(settings, [search_text for _, search_text, _ in batch])
            upsert_chunks(
                conn,
                [
                    ChunkRow(
                        source=SOURCE_EN,
                        lang="en",
                        surah=ayah.surah,
                        ayah=ayah.ayah,
                        part=0,
                        title=ayah.title,
                        surah_name=ayah.surah_name,
                        slug=ayah.slug,
                        content=ayah.text,
                        search_text=search_text,
                        content_hash=digest,
                        embedding=vector,
                    )
                    for (ayah, search_text, digest), vector in zip(batch, vectors, strict=True)
                ],
            )
            logger.info("Stored %d of %d", min(i + WRITE_BATCH, len(todo)), len(todo))

        deleted = delete_missing(conn, SOURCE_EN, {_key(a) for a in ayaat})

    return IngestReport(
        ayaat=len(ayaat),
        embedded=len(todo),
        unchanged=len(ayaat) - len(todo),
        deleted=deleted,
        seconds=round(time.perf_counter() - start, 1),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load the Tadabbur ayaat into the database.")
    parser.add_argument("--reset", action="store_true", help="drop the table and embed everything again")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # The embedding batches are logged by embed_texts; one line per write batch is enough here.
    logging.getLogger("rag_pipeline.embeddings_ollama").setLevel(logging.WARNING)

    report = ingest(get_settings(), reset=args.reset)
    print(
        f"{report.ayaat} ayaat: {report.embedded} embedded, {report.unchanged} unchanged, "
        f"{report.deleted} removed, in {report.seconds} s"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
