import pytest

from rag_pipeline.evaluate import ayaat_by_theme, load_questions, relevant_refs, score, summary


def test_score():
    assert score(["1:1", "2:2", "3:3"], {"2:2", "3:3"}) == {"hit": 1.0, "mrr": 0.5, "precision": 0.4}
    assert score([], {"2:2"}) == {"hit": 0.0, "mrr": 0.0, "precision": 0.0}


def test_only_the_first_k_count():
    assert score(["1:1", "2:2"], {"2:2"}, k=1)["hit"] == 0.0


def test_themes_come_from_the_front_matter_only(tmp_path):
    folder = tmp_path / "The Quran" / "2 - The Cow"
    folder.mkdir(parents=True)
    (folder / "2_153.md").write_text('---\nayah: 153 / 286\ntags: ["sabr", "salah"]\n---\ntags: ["hajj"]\n')
    (folder / "index.md").write_text('---\ntags: ["sabr"]\n---\n')
    assert ayaat_by_theme(tmp_path) == {"sabr": {"2:153"}, "salah": {"2:153"}}


def test_a_question_without_relevant_ayaat_is_an_error():
    with pytest.raises(ValueError, match="en-01"):
        relevant_refs({"id": "en-01", "kind": "theme", "theme": "no_such_theme"}, {})


def test_the_question_set():
    questions = load_questions()
    assert len({q["id"] for q in questions}) == len(questions) == 75
    assert [sum(q["kind"] == k and q["lang"] == lang for q in questions)
            for k, lang in (("theme", "en"), ("theme", "ur"), ("word", "en"))] == [40, 20, 15]


def test_summary_averages_each_group():
    row = {"mode": "vector", "group": "theme en", "mrr": 1.0, "precision": 0.2, "seconds": 0.1}
    table = summary([{**row, "hit": 1.0}, {**row, "hit": 0.0}])
    assert "| vector | theme en | 2 | 0.50 | 1.00 | 0.20 | 0.10 |" in table
