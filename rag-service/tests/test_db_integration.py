"""Tests against a real pgvector database.

They are skipped unless RAG_TEST_DATABASE=1 is set. They create and drop the
`chunks` table, so they only ever run in a separate throwaway database
(RAG_TEST_PGDATABASE, default "rag_test"), never in the one that holds real data.

    docker compose up -d db
    docker compose exec db createdb -U postgres rag_test
    RAG_TEST_DATABASE=1 PGPORT=5433 pytest -m integration
"""
import os

import pytest

from rag_pipeline import ingest_tadabbur, retrieval
from rag_pipeline.db_pgvector import (
    ChunkRow,
    SchemaMismatchError,
    corpus_stats,
    db_connection,
    delete_missing,
    ensure_schema,
    existing_hashes,
    reset_schema,
    upsert_chunks,
)
from rag_pipeline.retrieval import dense_search, retrieve, sparse_search

from .conftest import make_settings
from .test_corpus import NOTE

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RAG_TEST_DATABASE") != "1", reason="set RAG_TEST_DATABASE=1 to run"),
]

# (surah, ayah, text, embedding). The vectors are made up so that the nearest neighbour is obvious.
ROWS = [
    (2, 153, "O you who have believed, seek help through patience and prayer.", [1.0, 0.0, 0.0, 0.0]),
    (4, 2, "And give to the orphans their properties.", [0.0, 1.0, 0.0, 0.0]),
    (94, 6, "Indeed, with hardship will be ease.", [0.0, 0.0, 1.0, 0.0]),
]


def _row(surah, ayah, text, vector, digest="h") -> ChunkRow:
    return ChunkRow(
        source="sahih_international",
        lang="en",
        surah=surah,
        ayah=ayah,
        part=0,
        title=f"Test {surah}:{ayah}",
        surah_name="The Test",
        slug=f"the-quran/{surah}---the-test/{surah}_{ayah}",
        content=text,
        search_text=text,
        content_hash=digest,
        embedding=vector,
    )


def _settings(tmp_path, **overrides):
    return make_settings(
        tmp_path,
        pg_host=os.getenv("PGHOST", "localhost"),
        pg_port=int(os.getenv("PGPORT", "5433")),
        pg_user=os.getenv("PGUSER", "postgres"),
        pg_password=os.getenv("PGPASSWORD", "postgres"),
        pg_database=os.getenv("RAG_TEST_PGDATABASE", "rag_test"),
        **overrides,
    )


@pytest.fixture
def db(tmp_path):
    settings = _settings(tmp_path, embedding_dim=4)
    with db_connection(settings) as conn:
        reset_schema(conn)
        ensure_schema(conn, settings)
        upsert_chunks(conn, [_row(*r) for r in ROWS])
        yield settings, conn
        reset_schema(conn)


def test_schema_can_be_created_twice(db):
    settings, conn = db
    ensure_schema(conn, settings)


def test_vector_search_returns_the_nearest_ayah_first(db):
    settings, conn = db
    result = dense_search(conn, settings, [0.1, 0.9, 0.0, 0.0], top_k=3)

    assert result[0].ref == "4:2"
    assert result[0].slug == "the-quran/4---the-test/4_2"
    assert len(result) == 3


def test_keyword_search_matches_a_whole_question(db):
    settings, conn = db
    # Most words of the question are not in the text. An AND query would find nothing.
    result = sparse_search(conn, settings, "How should the orphans and their wealth be treated?", top_k=3)

    assert result, "the words are joined with OR, so partial matches are found"
    assert result[0].ref == "4:2"


def test_keyword_search_uses_word_stems(db):
    settings, conn = db
    # "orphan" matches "orphans" only through the English stemmer.
    assert [c.ref for c in sparse_search(conn, settings, "orphan", top_k=3)] == ["4:2"]


def test_hybrid_retrieve_end_to_end(db, monkeypatch):
    settings, _conn = db
    monkeypatch.setattr(retrieval, "embed_query", lambda s, q: [0.9, 0.1, 0.0, 0.0])

    result = retrieve(settings, "patience", mode="hybrid")

    assert result[0].ref == "2:153", "found by both searches, so it ranks first"


def test_upsert_replaces_a_changed_ayah_instead_of_adding_one(db):
    _settings, conn = db
    upsert_chunks(conn, [_row(4, 2, "A new wording.", [0.0, 1.0, 0.0, 0.0], digest="h2")])

    assert existing_hashes(conn, "sahih_international")[(4, 2, 0)] == "h2"
    assert corpus_stats(conn) == [{"source": "sahih_international", "lang": "en", "chunks": 3, "surahs": 3}]


def test_ayaat_no_longer_in_the_corpus_are_deleted(db):
    _settings, conn = db

    assert delete_missing(conn, "sahih_international", {(2, 153, 0), (94, 6, 0)}) == 1
    assert set(existing_hashes(conn, "sahih_international")) == {(2, 153, 0), (94, 6, 0)}


def test_changed_embedding_size_is_detected(db, tmp_path):
    _unused, conn = db
    with pytest.raises(SchemaMismatchError, match="--reset"):
        ensure_schema(conn, _settings(tmp_path, embedding_dim=8))


def test_a_second_ingest_embeds_only_what_changed(tmp_path, monkeypatch):
    content = tmp_path / "content"
    surah = content / "The Quran" / "2 - The Cow"
    surah.mkdir(parents=True)
    for number in (1, 2):
        (surah / f"2_{number}.md").write_text(NOTE, encoding="utf-8")
    settings = _settings(tmp_path, embedding_dim=4, content_dir=content)

    embedded: list[str] = []

    def fake_embed(_settings, texts):
        embedded.extend(texts)
        return [[0.5, 0.5, 0.0, 0.0] for _ in texts]

    monkeypatch.setattr(ingest_tadabbur, "embed_texts", fake_embed)

    first = ingest_tadabbur.ingest(settings, reset=True)
    second = ingest_tadabbur.ingest(settings)
    (surah / "2_2.md").write_text(NOTE.replace("Ever-Living", "Ever Living"), encoding="utf-8")
    (surah / "2_1.md").unlink()
    third = ingest_tadabbur.ingest(settings)

    try:
        assert (first.embedded, first.unchanged) == (2, 0)
        assert (second.embedded, second.unchanged) == (0, 2), "nothing changed, nothing is embedded"
        assert (third.embedded, third.deleted) == (1, 1)
        assert len(embedded) == 3
    finally:
        with db_connection(settings) as conn:
            reset_schema(conn)
