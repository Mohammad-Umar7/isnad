"""Step 1: SemanticHadith KG v2 (Turtle) -> flat JSON tables in data/derived/.

Outputs
  collections.json        the six collections
  chapters.jsonl          chapter id, collection, number, English/Arabic title
  hadith.jsonl            one row per report: ids, numbers, Arabic/English text,
                          the collection's own cross-references
  chains.jsonl            one row per chain position: hadith, position, narrator
  narrators_sh.jsonl      SemanticHadith's narrator records

Chain order: position 0 is the root of the chain (the transmitter closest to
the Prophet), the last position is the compiler's own teacher. The compiler
(al-Bukhari, Muslim, ...) is not part of the recorded chain.
"""

from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ttl_reader import Literal, iter_subjects  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "SemanticHadithKGV2.ttl"
OUT = ROOT / "data" / "derived"

COLLECTIONS = {
    "SB": {"name": "Sahih al-Bukhari", "name_ar": "صحيح البخاري", "compiler": "al-Bukhari", "died_ah": 256, "order": 1},
    "SM": {"name": "Sahih Muslim", "name_ar": "صحيح مسلم", "compiler": "Muslim ibn al-Hajjaj", "died_ah": 261, "order": 2},
    "SD": {"name": "Sunan Abi Dawud", "name_ar": "سنن أبي داود", "compiler": "Abu Dawud", "died_ah": 275, "order": 3},
    "JT": {"name": "Jami at-Tirmidhi", "name_ar": "جامع الترمذي", "compiler": "al-Tirmidhi", "died_ah": 279, "order": 4},
    "SN": {"name": "Sunan an-Nasa'i", "name_ar": "سنن النسائي", "compiler": "al-Nasa'i", "died_ah": 303, "order": 5},
    "IM": {"name": "Sunan Ibn Majah", "name_ar": "سنن ابن ماجه", "compiler": "Ibn Majah", "died_ah": 273, "order": 6},
}

HADITH_ID = re.compile(r"^(SB|SM|SD|JT|SN|IM)-HD(\d+)$")
QID = re.compile(r"(Q\d+)")


def lit(v) -> str | None:
    return v.value if isinstance(v, Literal) else (str(v) if v is not None else None)


def by_lang(subject, pred: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for v in subject.all(pred):
        if isinstance(v, Literal) and v.value and v.value != "0":
            out.setdefault(v.lang or "xx", v.value)
    return out


def as_int(v) -> int | None:
    s = lit(v)
    if s is None:
        return None
    m = re.search(r"-?\d+", s)
    return int(m.group()) if m else None


def main() -> int:
    if not RAW.exists():
        print("missing data/raw/SemanticHadithKGV2.ttl - run pipeline/download.py first")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    hadith: dict[str, dict] = {}
    texts: dict[str, str] = {}  # hadith id -> English matn from the HadithText node
    chain_root: dict[str, str] = {}  # chain id -> root segment
    chain_of_hadith: dict[str, str] = {}
    seg_narrator: dict[str, str] = {}
    seg_next: dict[str, str] = {}  # segment -> the segment it precedes (towards the compiler)
    narrators: list[dict] = []
    chapters: list[dict] = []
    kinds = Counter()

    for s in iter_subjects(RAW):
        t = set(s.types)
        if "Hadith" in t:
            m = HADITH_ID.match(s.id)
            if not m:
                continue
            kinds["hadith"] += 1
            full = by_lang(s, "fullHadithText")
            hadith[s.id] = {
                "id": s.id,
                "collection": m.group(1),
                "seq": int(m.group(2)),
                "ref": lit(s.one("hadithReferenceNo")),
                "chapter": lit(s.one("isPartOfChapter")),
                "type_ar": lit(s.one("hadithType")),
                "grade_ar": lit(s.one("hadithGrade")),
                "text_ar": full.get("ar"),
                "full_en": full.get("en"),
                "see_also": [v for v in s.all("rdfs:seeAlso") if isinstance(v, str)],
                "similar": [v for v in s.all("isSimilar") if isinstance(v, str)],
                "strongly_similar": [v for v in s.all("isStronglySimilar") if isinstance(v, str)],
                "url": lit(s.one("hadithURL")),
            }
            chain = s.one("hasNarratorChain")
            if chain:
                chain_of_hadith[s.id] = chain
        elif "HadithText" in t:
            kinds["text"] += 1
            owner = s.one("isPartOfHadith")
            en = s.text("hadithText", "en")
            if owner and en:
                texts[owner] = en
        elif "NarratorChain" in t:
            kinds["chain"] += 1
            root = s.one("hasRootNarratorSegment")
            if root:
                chain_root[s.id] = root
        elif "RootNarratorChainSegment" in t or "NarratorChainSegment" in t:
            kinds["segment"] += 1
            n = s.one("refersToNarrator")
            if n:
                seg_narrator[s.id] = n
            nxt = s.one("precedes")
            if nxt:
                seg_next[s.id] = nxt
        elif "HadithNarrator" in t:
            kinds["narrator"] += 1
            name = by_lang(s, "name")
            wikidata = sorted({q for v in s.all("dbp:residence") + s.all("dbp:deathPlace") for q in QID.findall(str(v))})
            narrators.append(
                {
                    "id": s.id,
                    "num": as_int(s.one("narratorID")),
                    "name_ar": name.get("ar") or next(iter(name.values()), None),
                    "popular_name": lit(s.one("popularName")),
                    "teknonym": lit(s.one("teknonym")),
                    "title": lit(s.one("title")),
                    "lineage": lit(s.one("lineage")),
                    "office": lit(s.one("office")),
                    "client_of": lit(s.one("hasMaster")),
                    "generation": as_int(s.one("generation")),
                    "death_year": as_int(s.one("deathYear")),
                    "death_place": lit(s.one("deathPlace")),
                    "residence": lit(s.one("residence")),
                    "wikidata": wikidata,
                    "concealment": lit(s.one("concealment")),
                    "url": lit(s.one("narratorURL")),
                }
            )
        elif "HadithChapter" in t:
            kinds["chapter"] += 1
            names = by_lang(s, "name")
            chapters.append(
                {
                    "id": s.id,
                    "collection": s.id.split("-")[0],
                    "book": lit(s.one("isPartOfBook")),
                    "num": as_int(s.one("hadithChapterNo")),
                    "title_en": names.get("en"),
                    "title_ar": names.get("ar"),
                }
            )

    # Walk every chain from its root segment towards the compiler.
    chain_rows = []
    broken = 0
    for hid, chain in chain_of_hadith.items():
        seg = chain_root.get(chain)
        seen, order = set(), []
        while seg and seg not in seen:
            seen.add(seg)
            n = seg_narrator.get(seg)
            if n:
                order.append(n)
            seg = seg_next.get(seg)
        if not order:
            broken += 1
        for pos, n in enumerate(order):
            chain_rows.append({"hadith": hid, "pos": pos, "narrator": n})
        hadith[hid]["chain_len"] = len(order)

    for hid, en in texts.items():
        if hid in hadith:
            hadith[hid]["text_en"] = en

    (OUT / "collections.json").write_text(
        json.dumps([{"code": k, **v} for k, v in COLLECTIONS.items()], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_jsonl(OUT / "hadith.jsonl", sorted(hadith.values(), key=lambda h: (COLLECTIONS[h["collection"]]["order"], h["seq"])))
    write_jsonl(OUT / "chains.jsonl", chain_rows)
    write_jsonl(OUT / "narrators_sh.jsonl", sorted(narrators, key=lambda n: n["num"] or 0))
    write_jsonl(OUT / "chapters.jsonl", chapters)

    per_coll = Counter(h["collection"] for h in hadith.values())
    lens = Counter(min(h.get("chain_len", 0), 12) for h in hadith.values())
    print(f"parsed {dict(kinds)} in {time.time() - t0:.1f}s")
    print(f"hadith per collection: {dict(per_coll)}")
    print(f"chain positions: {len(chain_rows):,}; hadith without a chain: {broken}")
    print(f"chain length histogram: {dict(sorted(lens.items()))}")
    print(f"English matn on {sum(1 for h in hadith.values() if h.get('text_en'))} reports")
    gen = Counter(n["generation"] for n in narrators)
    print(f"narrators by generation: {dict(sorted((k or 0, v) for k, v in gen.items()))}")
    return 0


def write_jsonl(path: Path, rows) -> None:
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    sys.exit(main())
