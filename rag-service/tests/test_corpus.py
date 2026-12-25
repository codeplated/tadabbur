import pytest

from rag_pipeline.corpus import CorpusError, load_ayaat, parse_ayah, quartz_slug, text_for_search

# The shape the generator writes, shortened. Urdu, Arabic and tafsir must not leak into the English text.
NOTE = """---
title: "Al-Baqarah 2:255"
surah: 2 / 114
surah_name: The Cow / البقرة / گائے
ayah: 255 / 286
type: medinan
tags: ["tawheed", "asma_ul_husna"]
cssclasses: [ayah]
---
<!-- GENERATED:START -->
# Al-Baqarah 2:255

## Arabic

<p lang="ar">ٱللَّهُ لَآ إِلَٰهَ إِلَّا هُوَ</p>

## English (Sahih International)

Allah - there is no deity except Him,
the Ever-Living, the Sustainer of [all] existence.

## Urdu (Syed Abul A'la Maududi)

اللہ، وہ زندۂ جاوید ہستی

## Themes

[[tags/tawheed|Tawheed]]

<details class="tafsir">
<summary>Tafsir</summary>
tafsir text
</details>

<!-- GENERATED:END -->
## Tafsir Notes
"""


def test_an_ayah_note_gives_its_reference_title_and_english_text():
    ayah = parse_ayah(NOTE, "The Quran/2 - The Cow/2_255.md")

    assert (ayah.surah, ayah.ayah, ayah.ref) == (2, 255, "2:255")
    assert ayah.title == "Al-Baqarah 2:255"
    assert ayah.surah_name == "The Cow"
    assert ayah.text == "Allah - there is no deity except Him, the Ever-Living, the Sustainer of [all] existence."
    assert ayah.slug == "the-quran/2---the-cow/2_255"


def test_theme_tags_are_kept_out_of_the_searched_text():
    # The test set is built from the tags. If they were searchable, keyword search would find answers by label.
    searched = text_for_search(parse_ayah(NOTE, "The Quran/2 - The Cow/2_255.md"))

    assert "tawheed" not in searched.lower()
    assert searched.startswith("Al-Baqarah 2:255 (The Cow)")


@pytest.mark.parametrize(
    "path, slug",
    [
        ("The Quran/1 - The Opener/1_1.md", "the-quran/1---the-opener/1_1"),
        ('The Quran/50 - The Letter "Qaf"/50_1.md', "the-quran/50---the-letter-qaf/50_1"),
        ("The Quran/62 - The Congregation, Friday/62_9.md", "the-quran/62---the-congregation,-friday/62_9"),
    ],
)
def test_slug_matches_the_url_quartz_builds(path, slug):
    assert quartz_slug(path) == slug


def test_a_note_without_english_is_refused():
    broken = NOTE.replace("## English (Sahih International)", "## Something else")
    with pytest.raises(CorpusError, match="English"):
        parse_ayah(broken, "The Quran/2 - The Cow/2_255.md")


def test_ayaat_are_loaded_in_quran_order_and_other_files_are_skipped(tmp_path):
    surah = tmp_path / "The Quran" / "2 - The Cow"
    surah.mkdir(parents=True)
    for number in (10, 2, 1):
        (surah / f"2_{number}.md").write_text(NOTE, encoding="utf-8")
    (surah / "index.md").write_text("# The Cow", encoding="utf-8")

    ayaat = load_ayaat(tmp_path)

    assert [a.ref for a in ayaat] == ["2:1", "2:2", "2:10"]


def test_a_wrong_content_folder_is_reported(tmp_path):
    with pytest.raises(CorpusError, match="CONTENT_DIR"):
        load_ayaat(tmp_path)


def test_footnotes_and_markers_stay_out_of_the_text():
    note = (
        '---\ntitle: "Al-Baqarah 2:2"\nsurah_name: "The Cow / x / y"\n---\n'
        "## English (Sahih International)\n\nConscious of Allāh<sup>[8]</sup> -\n\n"
        '<p class="footnote"><sup>[8]</sup> Literally, taqwā.</p>\n\n## Urdu (x)\n\nu\n'
    )
    ayah = parse_ayah(note, "The Quran/2 - The Cow/2_2.md")
    assert ayah.text == "Conscious of Allāh -"
    assert text_for_search(ayah).endswith("Conscious of Allah -")
