import json
from contextlib import contextmanager

import psycopg2
import pytest
from fastapi.testclient import TestClient

from app import main
from rag_pipeline.llm import LLMError


@pytest.fixture
def client(settings, monkeypatch):
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    return TestClient(main.app)


# --- query ----------------------------------------------------------------


def test_query_returns_answer_sources_and_timings(client, monkeypatch):
    def fake_run(settings, query, mode=None):
        return {
            "answer": f"Answer to: {query} ({mode})",
            "sources": [{"number": 1, "ref": "2:153", "title": "Al-Baqarah 2:153", "url": "u", "text": "x"}],
            "timings": {"retrieval_seconds": 0.1},
        }

    monkeypatch.setattr(main, "run_query", fake_run)
    response = client.post("/query", json={"query": "What is patience?", "mode": "keyword"})

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Answer to: What is patience? (keyword)"
    assert body["sources"][0]["number"] == 1
    assert body["timings"] == {"retrieval_seconds": 0.1}


@pytest.mark.parametrize("payload", [{"query": ""}, {}, {"query": "x", "mode": "magic"}, {"query": "x" * 1001}])
def test_query_rejects_invalid_input(client, payload):
    assert client.post("/query", json=payload).status_code == 422


def test_model_failure_becomes_a_clear_502(client, monkeypatch):
    def failing(settings, query, mode=None):
        raise LLMError("Ollama is not reachable at http://localhost:11434. Is it running?")

    monkeypatch.setattr(main, "run_query", failing)
    response = client.post("/query", json={"query": "hi"})

    assert response.status_code == 502
    assert "Ollama is not reachable" in response.json()["detail"]


def test_database_failure_becomes_a_clear_503_without_internal_details(client, monkeypatch):
    def failing(settings, query, mode=None):
        raise psycopg2.OperationalError("connection to server at 10.0.0.5 failed: password=secret")

    monkeypatch.setattr(main, "run_query", failing)
    response = client.post("/query", json={"query": "hi"})

    assert response.status_code == 503
    assert "database is not reachable" in response.json()["detail"]
    assert "secret" not in response.text


def read_events(response) -> list[dict]:
    return [json.loads(block[6:]) for block in response.text.split("\n\n") if block.startswith("data: ")]


def test_stream_sends_server_sent_events(client, monkeypatch):
    def fake_stream(settings, query, mode=None):
        yield {"type": "sources", "sources": []}
        yield {"type": "token", "text": "Hel"}
        yield {"type": "token", "text": "lo"}
        yield {"type": "done", "timings": {}}

    monkeypatch.setattr(main, "stream_query", fake_stream)
    response = client.post("/query/stream", json={"query": "hi"})

    assert response.headers["content-type"].startswith("text/event-stream")
    events = read_events(response)
    assert [e["type"] for e in events] == ["sources", "token", "token", "done"]
    assert "".join(e["text"] for e in events if e["type"] == "token") == "Hello"


def test_stream_reports_a_failure_as_an_error_event(client, monkeypatch):
    def failing_stream(settings, query, mode=None):
        yield {"type": "sources", "sources": []}
        raise LLMError("The model declined to answer this request.")

    monkeypatch.setattr(main, "stream_query", failing_stream)
    events = read_events(client.post("/query/stream", json={"query": "hi"}))

    assert events[-1] == {"type": "error", "message": "The model declined to answer this request."}


# --- status ---------------------------------------------------------------


def test_health_reports_an_unreachable_database_without_failing(client, monkeypatch):
    def no_database(_settings):
        raise psycopg2.OperationalError("down")

    monkeypatch.setattr(main, "db_connection", no_database)
    body = client.get("/health").json()

    assert body["status"] == "degraded"
    assert body["database"] == "unreachable"
    assert body["llm_provider"] == "ollama"
    assert body["llm_model"] == "qwen3:8b"


def test_index_page_is_served_with_its_fonts_and_logo(client):
    response = client.get("/")

    assert response.status_code == 200
    assert "Tadabbur" in response.text
    assert client.get("/static/logo.svg").status_code == 200
    assert client.get("/static/fonts/Literata-latin-normal-400.woff2").status_code == 200


def test_health_tells_the_page_where_the_site_is(client, monkeypatch):
    monkeypatch.setattr(main, "db_connection", _fake_db)
    assert client.get("/health").json()["site_url"] == "http://site.test"


def test_corpus_lists_what_is_loaded(client, monkeypatch):
    monkeypatch.setattr(main, "db_connection", _fake_db)
    stats = [{"source": "sahih_international", "lang": "en", "chunks": 6236, "surahs": 114}]
    monkeypatch.setattr(main, "corpus_stats", lambda conn: stats)

    assert client.get("/corpus").json()["sources"][0]["chunks"] == 6236


def test_missing_table_asks_for_an_ingest(client, monkeypatch):
    def no_table(settings, query, mode=None):
        raise psycopg2.errors.UndefinedTable("relation \"chunks\" does not exist")

    monkeypatch.setattr(main, "run_query", no_table)
    response = client.post("/query", json={"query": "hi"})

    assert response.status_code == 409
    assert "make ingest" in response.json()["detail"]


@contextmanager
def _fake_db(_settings):
    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql):
            pass

    class Conn:
        def cursor(self):
            return Cursor()

    yield Conn()
