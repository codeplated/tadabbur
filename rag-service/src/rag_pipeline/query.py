"""Query pipeline: retrieve -> rerank -> build prompt -> LLM -> answer with numbered sources."""
from __future__ import annotations

import time
from typing import Any, Iterator, List

from .config import Settings
from .llm import LLM, get_llm
from .prompts import format_prompt, get_template
from .reranker import rerank
from .retrieval import RetrievedChunk, retrieve

SYSTEM_PROMPT = (
    "You answer questions about the Quran in English, using only the ayaat you are given "
    "(Sahih International translation). Cite every ayah you rely on with its number. "
    "Do not quote or paraphrase ayaat that are not in the sources, and do not add opinions or rulings "
    "of your own. If the sources do not answer the question, say so plainly."
)

NO_RESULTS_ANSWER = "I could not find any ayaat about this."


def build_context(chunks: List[RetrievedChunk]) -> str:
    """Number the ayaat so the model can cite them as [1], [2], ..."""
    parts = []
    for number, c in enumerate(chunks, start=1):
        parts.append(f"[{number}] Quran {c.ref} ({c.surah_name})\n{c.content}")
    return "\n\n---\n\n".join(parts)


def build_sources(settings: Settings, chunks: List[RetrievedChunk]) -> List[dict]:
    """Source list for the API response. `number` matches the citation in the answer."""
    return [
        {"number": number, **c.to_source(settings.site_url)} for number, c in enumerate(chunks, start=1)
    ]


def find_chunks(
    settings: Settings, query: str, llm: LLM, mode: str | None = None
) -> tuple[List[RetrievedChunk], dict[str, float]]:
    """Retrieve and rerank. Returns the final chunks and how long each step took."""
    timings: dict[str, float] = {}
    start = time.perf_counter()
    candidates = retrieve(settings, query, mode=mode)
    timings["retrieval_seconds"] = round(time.perf_counter() - start, 3)

    start = time.perf_counter()
    chunks = rerank(settings, query, candidates, llm=llm)
    timings["rerank_seconds"] = round(time.perf_counter() - start, 3)
    return chunks, timings


def build_prompt(settings: Settings, query: str, chunks: List[RetrievedChunk]) -> str:
    return format_prompt(
        get_template(settings),
        context=build_context(chunks),
        query=query,
        citation_instruction=settings.citation_instruction,
    )


def stream_query(
    settings: Settings, query: str, llm: LLM | None = None, mode: str | None = None
) -> Iterator[dict[str, Any]]:
    """Run the pipeline and yield events as they happen.

    Events: {"type": "sources", "sources": [...]} once, then {"type": "token",
    "text": "..."} for each piece of the answer, then {"type": "done", "timings": {...}}.
    """
    llm = llm or get_llm(settings)
    chunks, timings = find_chunks(settings, query, llm, mode=mode)
    yield {"type": "sources", "sources": build_sources(settings, chunks)}

    start = time.perf_counter()
    if not chunks:
        # Nothing was retrieved, so there is nothing to ground an answer on.
        yield {"type": "token", "text": NO_RESULTS_ANSWER}
    else:
        for text in llm.stream(build_prompt(settings, query, chunks), system=SYSTEM_PROMPT):
            yield {"type": "token", "text": text}
    timings["generation_seconds"] = round(time.perf_counter() - start, 3)
    yield {"type": "done", "timings": timings}


def run_query(
    settings: Settings, query: str, llm: LLM | None = None, mode: str | None = None
) -> dict[str, Any]:
    """Run the full pipeline and return {"answer", "sources", "timings"}."""
    answer_parts: List[str] = []
    result: dict[str, Any] = {"sources": [], "timings": {}}
    for event in stream_query(settings, query, llm=llm, mode=mode):
        if event["type"] == "sources":
            result["sources"] = event["sources"]
        elif event["type"] == "token":
            answer_parts.append(event["text"])
        elif event["type"] == "done":
            result["timings"] = event["timings"]
    result["answer"] = "".join(answer_parts).strip()
    return result
