"""Step 2: AR-Sanad narrator data (CSV) -> data/derived/narrators_ar.jsonl.

Each AR-Sanad row is one narrator from the biographical dictionaries
(Tahdhib al-Kamal / Taqrib al-Tahdhib / al-Kashif lineage) with:
  * Ibn Hajar's verbal grade (Taqrib) and al-Dhahabi's (al-Kashif)
  * Ibn Hajar's generation (tabaqa), birth/death year (AH)
  * the cities the narrator lived in, died in and travelled to
  * the narrator's teachers and students *as listed in the dictionary*

That last field matters: it is biographical evidence of who heard from whom,
recorded independently of any single chain, so ISNAD can say whether a hop in
a chain is "biographically attested" rather than merely "recorded".

We deliberately drop the dictionary's doctrinal notes (madhhab, accusations
of sectarian leaning): ISNAD analyses transmission structure, not creed.
"""

from __future__ import annotations

import ast
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from grades import map_grade, parse_tabaqa  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "ar_sanad_narrators.csv"
OUT = ROOT / "data" / "derived" / "narrators_ar.jsonl"

csv.field_size_limit(1 << 26)


def clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip().strip(".").strip()
    return None if v in ("", "-") else v


def year(v: str | None) -> int | None:
    v = clean(v)
    if not v:
        return None
    m = re.search(r"\d{1,4}", v)
    return int(m.group()) if m else None


def id_list(v: str | None) -> list[int]:
    v = clean(v)
    if not v:
        return []
    try:
        return [int(x) for x in ast.literal_eval(v)]
    except (ValueError, SyntaxError):
        return [int(x) for x in re.findall(r"\d+", v)]


def name_list(v: str | None) -> list[str]:
    v = clean(v)
    if not v:
        return []
    try:
        out = ast.literal_eval(v)
        return [s.strip() for s in out if isinstance(s, str) and s.strip()]
    except (ValueError, SyntaxError):
        return [v]


def cities(v: str | None) -> list[str]:
    v = clean(v)
    if not v:
        return []
    parts = re.split(r"[،,]", v)
    out = []
    for p in parts:
        p = re.sub(r"^(نزيل|سكن|من أهل)\s+", "", p.strip()).strip(" .")
        if p and p != "-" and p not in out:
            out.append(p)
    return out


def grade_dict(raw: str | None, critic: str, source: str) -> dict | None:
    g = map_grade(raw)
    if g is None:
        return None
    return {
        "critic": critic,
        "source": source,
        "raw": g.raw,
        "rank": g.rank,
        "label": g.label,
        "disputed_companion": g.disputed_companion,
    }


def main() -> int:
    if not RAW.exists():
        print("missing data/raw/ar_sanad_narrators.csv - run pipeline/download.py first")
        return 1
    rows = []
    with RAW.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rows.append(
                {
                    "ar_id": int(r["id"]),
                    "name": clean(r["name"]),
                    "variants": name_list(r["namings"]),
                    "fame": clean(r["shuhra"]),
                    "laqab": clean(r["laqab"]),
                    "nisbas": [s.strip() for s in re.split(r"[،,]", clean(r["nasab"]) or "") if s.strip()],
                    "kunya": clean(r["kunia"]),
                    "kinship": clean(r["selat_karaba"]),
                    "birth_year": year(r["birth_year"]),
                    "death_year": year(r["death_year"]),
                    "tabaqa": parse_tabaqa(r["tabaqa"]),
                    "tabaqa_raw": clean(r["tabaqa"]),
                    "lived": cities(r["living_city"]),
                    "died_in": cities(r["death_city"]),
                    "travelled": cities(r["journey_city"]),
                    "grade_ibn_hajar": grade_dict(r["Ibnhajar_rank"], "Ibn Hajar al-Asqalani", "Taqrib al-Tahdhib"),
                    "grade_dhahabi": grade_dict(r["zahabi_rank"], "al-Dhahabi", "al-Kashif"),
                    "teachers": id_list(r["narrated_from"]),
                    "students": id_list(r["narrated_to"]),
                }
            )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    ids = {r["ar_id"] for r in rows}
    dangling = sum(1 for r in rows for t in r["teachers"] if t not in ids)
    edges = sum(len(r["teachers"]) for r in rows)
    print(f"{len(rows):,} narrators -> {OUT.relative_to(ROOT)}")
    print(f"teacher links: {edges:,} ({dangling} point outside the table)")
    print(f"with Ibn Hajar grade: {sum(1 for r in rows if r['grade_ibn_hajar'])}, "
          f"al-Dhahabi: {sum(1 for r in rows if r['grade_dhahabi'])}, "
          f"death year: {sum(1 for r in rows if r['death_year'])}, tabaqa: {sum(1 for r in rows if r['tabaqa'])}")
    print("top cities lived:", Counter(c for r in rows for c in r["lived"]).most_common(12))
    return 0


if __name__ == "__main__":
    sys.exit(main())
