"""Read the Tadabbur corpus: one record per ayah, from the Quartz content folder.

Every ayah has its own note at "The Quran/<n> - <name>/<surah>_<ayah>.md". The
generator writes it with front matter (title, surah, ayah) and fixed sections
("## Arabic", "## English (Sahih International)", "## Urdu ...", "## Themes",
then the tafsir). Only the English translation is read for now.

The theme tags are deliberately left out of the text that is searched. The
test set is built from them, and a chunk that contained its own theme names
would let keyword search find the answers by their labels.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, List

QURAN_FOLDER = "The Quran"
SOURCE_EN = "sahih_international"

_AYAH_FILE = re.compile(r"^(\d+)_(\d+)\.md$")
_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
_ENGLISH = re.compile(r"^## English[^\n]*\n(.*?)(?=^## |^<details|^<!-- GENERATED:END|\Z)", re.S | re.M)
# The translation's footnotes stand under it, and their markers ("[8]") in it.
_FOOTNOTE = re.compile(r'<p class="footnote">.*?</p>', re.S)
_MARKER = re.compile(r"<sup>\[\d+\]</sup>")
_SLUG_DROP = re.compile(r'["?#&%]')


class CorpusError(ValueError):
    """An ayah note does not have the shape the generator writes."""


@dataclass(frozen=True)
class Ayah:
    surah: int
    ayah: int
    title: str  # "Al-Baqarah 2:255"
    surah_name: str  # "The Cow"
    text: str  # the English translation
    slug: str  # the page's path on the site, "the-quran/2---the-cow/2_255"

    @property
    def ref(self) -> str:
        return f"{self.surah}:{self.ayah}"


def quartz_slug(relative_path: str) -> str:
    """The URL path Quartz gives a content file.

    "The Quran/2 - The Cow/2_255.md" -> "the-quran/2---the-cow/2_255". Quartz drops
    a few characters (so 'The Letter "Qaf"' -> "the-letter-qaf"), turns spaces
    into dashes and lowercases. Checked against all 6,236 pages of a site build.
    """
    path = re.sub(r"\.md$", "", relative_path.replace("\\", "/"))
    path = _SLUG_DROP.sub("", path)
    return re.sub(r"\s", "-", path).lower()


def _front_matter_value(front_matter: str, key: str) -> str:
    match = re.search(rf"^{key}:\s*(.*)$", front_matter, re.M)
    if not match:
        return ""
    return match.group(1).strip().strip('"')


def parse_ayah(markdown: str, relative_path: str) -> Ayah:
    """Read one ayah note. relative_path is the file's path inside the content folder."""
    file_match = _AYAH_FILE.match(Path(relative_path).name)
    if not file_match:
        raise CorpusError(f"Not an ayah file name: {relative_path}")
    surah, ayah = int(file_match.group(1)), int(file_match.group(2))

    front = _FRONT_MATTER.match(markdown)
    if not front:
        raise CorpusError(f"No front matter in {relative_path}")
    title = _front_matter_value(front.group(1), "title") or f"{surah}:{ayah}"
    # surah_name is "The Cow / البقرة / گائے": the English name comes first.
    surah_name = _front_matter_value(front.group(1), "surah_name").split(" / ")[0].strip()

    english = _ENGLISH.search(markdown)
    text = _MARKER.sub("", _FOOTNOTE.sub("", english.group(1))) if english else ""
    text = " ".join(text.split())
    if not text:
        raise CorpusError(f"No English translation in {relative_path}")

    return Ayah(
        surah=surah,
        ayah=ayah,
        title=title,
        surah_name=surah_name,
        text=text,
        slug=quartz_slug(relative_path),
    )


def iter_ayah_files(content_dir: Path) -> Iterator[Path]:
    quran = content_dir / QURAN_FOLDER
    if not quran.is_dir():
        raise CorpusError(f"No '{QURAN_FOLDER}' folder in {content_dir}. Is CONTENT_DIR right?")
    for path in quran.glob("*/*.md"):
        if _AYAH_FILE.match(path.name):
            yield path


def load_ayaat(content_dir: Path) -> List[Ayah]:
    """Every ayah in the content folder, in Quran order."""
    ayaat = [
        parse_ayah(path.read_text(encoding="utf-8"), path.relative_to(content_dir).as_posix())
        for path in iter_ayah_files(content_dir)
    ]
    return sorted(ayaat, key=lambda a: (a.surah, a.ayah))


def fold_accents(text: str) -> str:
    """"Allāh" -> "Allah": readers type it plain, and Postgres does not match the two."""
    decomposed = unicodedata.normalize("NFD", text)
    return unicodedata.normalize("NFC", re.sub("[\u0300-\u036f]", "", decomposed))


def text_for_search(ayah: Ayah) -> str:
    """What is embedded and keyword-indexed: the reference, the surah's name and the translation.

    The name gives a short ayah some context, the same way myRAG puts the
    document title in front of each chunk.
    """
    return fold_accents(f"{ayah.title} ({ayah.surah_name})\n\n{ayah.text}")
