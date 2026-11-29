"""Step 4c: a named scholar's grading for the reports of the four Sunan.

ISNAD itself never grades a report: grading is a scholar's judgement, and
scholars differ. What it can do is show, with their name on it, the grading
that sunnah.com prints under each hadith of the four Sunan:

  Sunan Abi Dawud                         al-Albani
  Jami at-Tirmidhi, Sunan an-Nasa'i,       Darussalam (the grading printed in
  Sunan Ibn Majah                           Darussalam's English edition)

Al-Bukhari and Muslim carry no grade line there; both books set out to
include only authentic reports, and the site says so instead.

Each of our reports was matched to its sunnah.com entry by its Arabic text in
pipeline/references.py (data/references/sunnah_com.tsv, column `cite`). This
script repeats that match, checks it gives the same citations, reads the
grade line(s) of the matched entry from the cached pages and writes

  data/references/sunnah_grades.tsv
    id  cite  by  grade  class

  by     albani | darussalam, the scholar or edition sunnah.com names
  grade  the grade as sunnah.com prints it, without the name in brackets
         ("Sahih", "Hasan Sahih", "Da'if in chain", "1: Hasan 2: Da'if").
         Only spelling variants of the same word are unified (Da if, Da,if,
         Daif, Da`if -> Da'if; curly quotes -> straight); the few grade
         lines that are not a grade at all (a stray number) are dropped.
  class  sahih | hasan | daif | mawdu | mixed | other, from the grade's
         first word, used only to colour the label: the words are shown as
         printed

A report can have two rows (Jami at-Tirmidhi 2376 carries both al-Albani's
and Darussalam's grade), and a report with no grade line has none. Only the
grade words and the grader's name are kept from sunnah.com, never its text.
The pages are cached in data/raw/sunnah/ by references.py.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from references import DERIVED, NAME, OUT as REFERENCES, align, cite_of, sunnah_entries  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "references" / "sunnah_grades.tsv"

BOOKS = ("SD", "JT", "SN", "IM")  # al-Bukhari and Muslim carry no grade line
GRADERS = {"Al-Albani": "albani", "Darussalam": "darussalam"}

# spelling variants of the same word on sunnah.com, unified; nothing else
# about a grade is changed
SPELLING = [
    (r"[‘’`]", "'"),
    (r"\bDa(?:\s|,|)if\b", "Da'if"),
    (r"^Sah, Sahih$", "Sahih"),
    (r"^Sahih, Sahih$", "Sahih"),
]


def clean(grade: str) -> str | None:
    g = grade.strip()
    for pat, rep in SPELLING:
        g = re.sub(pat, rep, g)
    g = re.sub(r"\s*,\s*$", "", g).strip()
    if not g or re.fullmatch(r"[\d\s,.]+", g):
        return None  # a stray number on the page, not a grade
    return g


def split(line: str) -> tuple[str, str | None] | None:
    """'Sahih (Al-Albani)' -> ('albani', 'Sahih'); None for an unnamed grader."""
    m = re.match(r"^(.*?)\s*\((Al-Albani|Darussalam)\)\s*$", line)
    if not m:
        return None
    return GRADERS[m.group(2)], clean(m.group(1))


def grade_class(g: str) -> str:
    """The colour of the label: the grade's own first word, nothing inferred."""
    t = g.lower()
    if re.match(r"^1\s*:", t):
        return "mixed"  # graded part by part ("1: Hasan 2: Da'if")
    first = re.match(r"[a-z']+", t)
    first = first.group() if first else ""
    if first == "sahih":
        return "sahih"
    if first == "hasan":
        return "hasan"
    if first in ("da'if", "munkar", "shadh") or t.startswith("chain is da'if"):
        return "daif"
    if first in ("maudu", "maudu'", "mawdu", "mawdu'"):
        return "mawdu"
    return "other"


def main() -> int:
    lines = REFERENCES.read_text(encoding="utf-8").splitlines()
    cols = lines[0].split("\t")
    cited = {r["id"]: r for r in (dict(zip(cols, l.split("\t"))) for l in lines[1:] if l)}
    hadith = [json.loads(l) for l in (DERIVED / "hadith.jsonl").open(encoding="utf-8")]
    out = ["id\tcite\tby\tgrade\tclass"]
    for code in BOOKS:
        # sunnah.com repeats some numbers (51 in al-Tirmidhi: "391" is two
        # different entries with different grades), so a report takes the
        # grade of the very entry its text was matched to, not of its number.
        # The alignment is re-run (same inputs, same result) and checked
        # against the committed citations.
        ours = sorted((h for h in hadith if h["collection"] == code), key=lambda h: int(h["ref"]))
        theirs = sunnah_entries(code)
        found = align(code, ours, theirs)
        n = graded = dropped = 0
        classes: Counter = Counter()
        for h in ours:
            r = cited.get(h["id"])
            if not r or not r["cite"]:
                continue
            n += 1
            k = found[h["id"]][0]
            # (a report cited by its own number where sunnah.com mislabels the
            # entry, see references.py, still takes that entry's grade)
            if cite_of(code, theirs[k]["ref"])[0] != r["cite"] and r["cite"] != h["ref"]:
                raise SystemExit(f"{h['id']}: alignment differs from {REFERENCES.name}; re-run references.py")
            seen = set()
            for line in theirs[k]["grades"]:
                got = split(line)
                if not got or not got[1]:
                    dropped += 1
                    continue
                who, g = got
                if who in seen:
                    continue
                seen.add(who)
                classes[grade_class(g)] += 1
                out.append(f"{h['id']}\t{r['cite']}\t{who}\t{g}\t{grade_class(g)}")
            graded += bool(seen)
        print(f"{NAME[code]:<18} {n:>5} cited reports · {graded:>5} with a grade · "
              f"{dropped} grade lines dropped · {dict(classes)}")
    OUT.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(out) - 1} grades)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
