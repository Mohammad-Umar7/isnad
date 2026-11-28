"""Arabic text normalisation shared by the pipeline and the verification gate.

Arabic names and texts in the sources are written with different levels of
vocalisation (tashkil) and with orthographic variants of the same letters.
Two strings are compared only after both are folded the same way:

* tashkil, tatweel and Quranic annotation marks removed
* alef variants (أ إ آ ٱ) -> ا, alef maqsura ى -> ي, ta marbuta ة -> ه
* hamza carriers (ؤ ئ) -> و ي
* punctuation removed, whitespace collapsed
* in names, ابن is folded to بن so "ابن عيينة" and "بن عيينة" agree
"""

from __future__ import annotations

import re

_TASHKIL = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_PUNCT = re.compile(r"[^\w\s]|_", re.UNICODE)
_SPACE = re.compile(r"\s+")

_LETTERS = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ة": "ه",
        "ؤ": "و",
        "ئ": "ي",
    }
)


def fold(text: str | None) -> str:
    """Fold Arabic text for comparison. Latin text passes through lower-cased."""
    if not text:
        return ""
    text = _TASHKIL.sub("", text).translate(_LETTERS)
    text = _PUNCT.sub(" ", text)
    return _SPACE.sub(" ", text).strip().lower()


_BOUND = ("عبد", "ابو", "ابي", "ام")


def name_tokens(name: str | None) -> list[str]:
    """Tokens of a personal name with ابن/بن unified and compound names kept
    whole: "عبد الله" -> "عبد_الله", "ابو بكر" -> "ابو_بكر", so the
    ism + "بن" + father pattern lines up for every name."""
    raw = ["بن" if t in ("ابن", "بن") else t for t in fold(name).split()]
    out: list[str] = []
    i = 0
    while i < len(raw):
        t = raw[i]
        if t in _BOUND and i + 1 < len(raw) and raw[i + 1] != "بن":
            out.append(("ابو" if t == "ابي" else t) + "_" + raw[i + 1])
            i += 2
            continue
        out.append(t)
        i += 1
    return out


def content_tokens(name: str | None) -> set[str]:
    """Name tokens without the connective بن / بنت."""
    return {t for t in name_tokens(name) if t not in ("بن", "بنت")}
