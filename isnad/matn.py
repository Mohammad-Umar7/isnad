"""Separate a report's matn (the transmitted words) from its isnad, and turn
text into comparable shingles.

The Arabic text of a report starts with its chain ("haddathana X, 'an Y,
'an Z, qala: qala rasulullah ...") and then gives the matn, usually inside
quotation marks. We take, in order of preference:

1. the span between the first and last quotation mark, when it is long enough
   to be the matn rather than a quoted phrase inside the chain;
2. otherwise everything after the first salawat formula that follows the chain
   ("salla Allahu 'alayhi wa sallam");
3. otherwise the whole text.

Shingles are runs of three consecutive folded words. Two reports that share a
large share of their shingles transmit (nearly) the same words; that is how
ISNAD finds the same report across collections, and how the verification gate
finds the closest real report for a claimed quotation.
"""

from __future__ import annotations

import html
import re

from .arabic import fold

_QUOTES = re.compile(r'["“”«»]')
_SALAWAT = re.compile(r"صلي الله عليه وسلم")
_STOP = {"و", "في", "من", "علي", "الي", "عن", "ان", "قال", "ما", "لا", "يا", "ثم", "فقال", "قالت"}


def clean(text: str | None) -> str:
    return html.unescape(text or "").replace("‏", " ").strip()


def extract_matn(text_ar: str | None) -> str:
    """Best-effort matn of an Arabic report (unfolded, for display)."""
    text = clean(text_ar)
    if not text:
        return ""
    marks = [m.start() for m in _QUOTES.finditer(text)]
    if len(marks) >= 2:
        inner = text[marks[0] + 1 : marks[-1]].strip()
        if len(fold(inner)) >= 25:
            return inner
    folded = fold(text)
    m = _SALAWAT.search(folded)
    if m:
        # map the folded position back approximately by word count
        words_before = len(folded[: m.end()].split())
        words = text.split()
        tail = " ".join(words[words_before:]).strip(" :،,.")
        if len(fold(tail)) >= 25:
            return tail
    return text


def words(text: str) -> list[str]:
    return [w for w in fold(text).split() if w]


def shingles(text: str, k: int = 3) -> set[tuple[str, ...]]:
    """k-word shingles over folded text, skipping shingles made only of
    function words (they match everywhere)."""
    w = words(text)
    if len(w) < k:
        return {tuple(w)} if w else set()
    out = set()
    for i in range(len(w) - k + 1):
        sh = tuple(w[i : i + k])
        if all(t in _STOP for t in sh):
            continue
        out.add(sh)
    return out


def containment(a: set, b: set) -> float:
    """Share of the smaller set that appears in the larger one."""
    if not a or not b:
        return 0.0
    small, large = (a, b) if len(a) <= len(b) else (b, a)
    return len(small & large) / len(small)


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)
