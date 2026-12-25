"""Measure how well the search finds the right ayaat, on the questions in eval/questions.jsonl.

    python -m rag_pipeline.evaluate                       # vector, keyword, hybrid
    python -m rag_pipeline.evaluate --modes hybrid+rerank # one call to the language model a question

A theme question names one of the site's themes: the ayaat tagged with it are the
relevant ones, read from the notes' front matter. A word question lists its ayaat
itself: all that use one of its lemmas, from the word table in the generator.
Tags are not part of the searched text, so no search finds an ayah by its label.

The tags are one careful reading, not the only one: an untagged ayah can still be
a good answer. The numbers compare one setup with another; they are not a grade.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import time
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from typing import Iterable, List

from .config import Settings, get_settings
from .reranker import rerank
from .retrieval import retrieve

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = ROOT / "eval" / "questions.jsonl"
MODES = ("vector", "keyword", "hybrid", "hybrid+rerank")
K = 5

_NOTE = re.compile(r"^(\d+)_(\d+)\.md$")
_TAGS = re.compile(r"^tags: \[(.*)\]$", re.MULTILINE)


def load_questions(path: Path = QUESTIONS) -> List[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def ayaat_by_theme(content_dir: Path) -> dict[str, set[str]]:
    """The references ("2:153") of the ayaat under each theme."""
    themes: dict[str, set[str]] = defaultdict(set)
    for note in (content_dir / "The Quran").rglob("*_*.md"):
        name = _NOTE.match(note.name)
        if not name:
            continue
        front_matter = note.read_text(encoding="utf-8").split("\n---", 1)[0]
        tags = _TAGS.search(front_matter)
        for tag in re.findall(r'"([^"]+)"', tags[1]) if tags else ():
            themes[tag].add(f"{name[1]}:{name[2]}")
    return dict(themes)


def relevant_refs(question: dict, themes: dict[str, set[str]]) -> set[str]:
    refs = set(question["relevant"]) if question["kind"] == "word" else themes.get(question["theme"], set())
    if not refs:
        raise ValueError(f"{question['id']}: no relevant ayaat")
    return refs


def score(found: Iterable[str], relevant: set[str], k: int = K) -> dict[str, float]:
    """hit: is a relevant ayah among the first k; mrr: 1/rank of the first; precision: their share."""
    hits = [ref in relevant for ref in list(found)[:k]]
    return {
        "hit": float(any(hits)),
        "mrr": 1 / (hits.index(True) + 1) if any(hits) else 0.0,
        "precision": sum(hits) / k,
    }


def search(settings: Settings, question: str, mode: str) -> List[str]:
    if mode == "hybrid+rerank":
        chunks = rerank(replace(settings, rerank_mode="llm"), question, retrieve(settings, question, "hybrid"))
    else:
        chunks = retrieve(settings, question, mode)
    return [chunk.ref for chunk in chunks[:K]]


def evaluate(settings: Settings, questions: List[dict], modes: Iterable[str]) -> List[dict]:
    themes = ayaat_by_theme(settings.content_dir)
    results = []
    for mode in modes:
        for question in questions:
            started = time.perf_counter()
            found = search(settings, question["question"], mode)
            results.append({
                "mode": mode, "id": question["id"], "group": f"{question['kind']} {question['lang']}",
                "question": question["question"], "found": found, "seconds": time.perf_counter() - started,
                **score(found, relevant_refs(question, themes)),
            })
    return results


def summary(results: List[dict]) -> str:
    groups: dict[tuple[str, str], List[dict]] = defaultdict(list)
    for result in results:
        groups[result["mode"], result["group"]].append(result)
        groups[result["mode"], "all"].append(result)
    lines = [f"| Search | Questions | n | Hit@{K} | MRR@{K} | Precision@{K} | Median s |", "|---" * 7 + "|"]
    for (mode, group), rows in groups.items():
        hit, mrr, precision = (statistics.mean(row[name] for row in rows) for name in ("hit", "mrr", "precision"))
        seconds = statistics.median(row["seconds"] for row in rows)
        lines.append(f"| {mode} | {group} | {len(rows)} | {hit:.2f} | {mrr:.2f} | {precision:.2f} | {seconds:.2f} |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the search on eval/questions.jsonl.")
    parser.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES[:3]))
    parser.add_argument("--out", type=Path, help="also write every result here, as JSON lines")
    args = parser.parse_args()
    results = evaluate(get_settings(), load_questions(), args.modes)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results), encoding="utf-8")
    print(summary(results))


if __name__ == "__main__":
    main()
