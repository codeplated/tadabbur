import pytest

from rag_pipeline.config import get_settings


def test_defaults(monkeypatch):
    for name in ("LLM_PROVIDER", "SEARCH_MODE", "RERANK_MODE", "CONTENT_DIR", "SITE_URL", "PGPORT", "PGDATABASE"):
        monkeypatch.delenv(name, raising=False)

    settings = get_settings()

    assert settings.llm_provider == "ollama"
    assert settings.search_mode == "hybrid"
    assert settings.rerank_mode == "llm"
    # Its own database, apart from myRAG's on 5432.
    assert (settings.pg_port, settings.pg_database) == (5433, "tadabbur_rag")
    assert settings.site_url == "http://localhost:8080"
    # rag-service sits in the Quartz repo, next to the content folder.
    assert settings.content_dir.is_absolute()
    assert settings.content_dir.resolve().name == "content"


def test_values_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "Anthropic")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-haiku-4-5")
    monkeypatch.setenv("SITE_URL", "https://tadabbur.example/")

    settings = get_settings()

    assert settings.llm_provider == "anthropic"
    assert settings.active_llm_model == "claude-haiku-4-5"
    assert settings.site_url == "https://tadabbur.example", "no trailing slash, so links join cleanly"


def test_number_that_is_not_a_number_falls_back_to_the_default(monkeypatch):
    monkeypatch.setenv("RERANK_TOP_K", "many")
    assert get_settings().rerank_top_k == 5


@pytest.mark.parametrize("name", ["LLM_PROVIDER", "SEARCH_MODE", "RERANK_MODE"])
def test_unknown_choice_is_rejected_with_the_setting_name(monkeypatch, name):
    monkeypatch.setenv(name, "something-else")
    with pytest.raises(ValueError, match=name):
        get_settings()
