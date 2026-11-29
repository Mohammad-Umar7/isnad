"""Step 3: link SemanticHadith narrators to AR-Sanad narrators.

The two sources describe the same people with no shared identifier, so every
grade ISNAD shows depends on this step. It runs in two passes and records how
and how confidently each link was made (data/derived/narrator_links.jsonl).

Pass 1 - attributes. Candidates share the first three name tokens
("Yahya ibn Sa'id"). Each candidate is scored on:
  * length of the shared lineage (nasab) prefix of the full names
  * overlap of the popular name with the candidate's name variants
  * death year (agreement is strong evidence), compared as intervals: the
    dictionary's death is a range of opinions (narrators_ar death_min/max)
  * generation (SemanticHadith) vs Ibn Hajar's tabaqa
  * kunya, nisbas and cities in common

Vetoes (a candidate is dropped, whatever its score):
  * the SemanticHadith death year lies more than 15 years outside every
    death opinion the dictionary records
  * the dictionary's death is impossible for the narrator's generation in
    SemanticHadith (a Tabi'i of the third generation cannot have died in 8 AH)
  * a pair found wrong by hand (MANUAL_VETO, from the 2026-11 narrator audit)

Pass 2 - the graph itself. If narrator X heard from Y in the chains, the true
dictionary entry for X should list the dictionary entry for Y among its
teachers (or students). Every candidate gains a bonus for each chain
neighbour whose confident pass-1 link agrees with its dictionary lists. This
is collective entity resolution: the transmission network disambiguates
namesakes that attributes alone cannot (there are many "Muhammad ibn
Ibrahim"s; only one heard from 'Alqama and taught Yahya ibn Sa'id).

A link is accepted only with a clear score and a clear margin over the
runner-up; otherwise the narrator stays unlinked and ISNAD shows no grade
rather than a guessed one.

Each output row also carries the narrator's English display name:
name_en, name_en_exact (False when any part is a letter-by-letter
rendering, so the UI can mark it as approximate) and name_en_disambig (only
when another narrator would show the same English name).
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from isnad.arabic import content_tokens, fold, name_tokens  # noqa: E402
from translit import disambiguators, transliterate  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"

ACCEPT_SCORE = 9.0
ACCEPT_MARGIN = 3.0
HIGH_SCORE = 15.0
HIGH_MARGIN = 6.0
DEATH_VETO_YEARS = 15

# Plausible death years (AH) for each SemanticHadith generation, with a 10-year margin applied when used.
GENERATION_DEATHS = {1: (0, 120), 2: (20, 130), 3: (50, 150), 4: (80, 165), 5: (95, 180), 6: (100, 195),
                     7: (125, 215), 8: (145, 235), 9: (165, 255), 10: (190, 280), 11: (210, 300), 12: (220, 320)}

# Pairs (SemanticHadith id, AR-Sanad id) found wrong in the 2026-11 narrator audit.
MANUAL_VETO = {
    ("HN00739", 11919): "SH node 'Ayman' (gen 3) covers the Tabi'i Ayman mawla Ibn al-Zubayr (SN-HD4957); "
                        "AR 11919 is the Companion Ayman ibn Ubayd killed at Hunayn (d. 8)",
    ("HN06273", 2334): "SH node is Ayyash ibn al-Azraq (Abu Dawud's teacher, SD-HD0235), not Ayyash ibn al-Walid "
                       "al-Raqqam (AR 2334, linked to HN06274)",
    ("HN04644", 2433): "AR 2433 is Abu al-Zinad Abdullah ibn Dhakwan (linked to HN04798), not this narrator",
    ("HN05501", 1399): "Uthman ibn Umar ibn al-Haytham (d. 220) is not Uthman ibn Umar ibn Faris (AR 1399, d. 207)",
    ("HN04783", 950): "Abdullah ibn Hunayn is the father of AR 950 Ibrahim ibn Abdullah ibn Hunayn",
    ("HN07065", 113): "Muhammad ibn Abd al-Rahman ibn Abdullah is not Muhammad ibn Abd al-Rahman ibn Sa'd ibn "
                      "Zurara (AR 113, linked to HN07068)",
    ("HN05046", 5954): "a grandson (ibn Abd al-Rahman ibn Abi Bakr) is not AR 5954 Abdullah ibn Muhammad ibn Abi Bakr",
}
# SemanticHadith popular names that are another person's name (shown on the site as the narrator's name).
NAME_FIXES = {
    "HN06273": "عياش بن الأزرق",  # SH gives the Companion Ayyash ibn Abi Rabi'a al-Makhzumi
}


def load(name: str) -> list[dict]:
    with (DERIVED / name).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def split_multi(v: str | None) -> set[str]:
    if not v:
        return set()
    return {fold(p) for p in v.replace("،", ",").split(",") if p.strip()}


def prefix_len(a: list[str], b: list[str]) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def block_key(tokens: list[str]) -> tuple | None:
    """Blocking key: ism + ibn/bint + father ("يحيي بن سعيد"), or for a
    name known only by its kunya, the kunya plus the next token
    ("ابو_هند البجلي")."""
    if len(tokens) >= 3 and tokens[1] in ("بن", "بنت"):
        return tuple(tokens[:3])
    if len(tokens) >= 2 and tokens[0].startswith(("ابو_", "ام_")):
        return tuple(tokens[:2])
    return None


def death_interval(ar: dict) -> tuple[int, int] | None:
    lo, hi = ar.get("death_min"), ar.get("death_max")
    if lo is None or hi is None:
        y = ar.get("death_year")
        return (y, y) if y is not None else None
    return lo, hi


def death_gap(sh_death: int | None, ar: dict) -> int | None:
    """Years between the SemanticHadith death and the nearest dictionary opinion (0 = inside)."""
    iv = death_interval(ar)
    if sh_death is None or iv is None:
        return None
    lo, hi = iv
    if lo <= sh_death <= hi:
        return 0
    return min(abs(sh_death - lo), abs(sh_death - hi))


def veto(sh: dict, ar: dict, lineage: int = 0) -> str | None:
    """Why this candidate can never be the narrator, or None. `lineage` is the
    number of leading name tokens (ism, father, grandfather ...) the two share."""
    why = MANUAL_VETO.get((sh["id"], ar["ar_id"]))
    if why:
        return "manual: " + why
    gap = death_gap(sh.get("death_year"), ar)
    if gap is not None and gap > DEATH_VETO_YEARS:
        return f"death years {gap} years apart"
    iv = death_interval(ar)
    g = sh.get("generation")
    # a dictionary death impossible for his generation rules the candidate out, unless the two
    # records share five or more generations of lineage (then the dictionary's date is the error,
    # as for the Companion Mu'awiya ibn Hayda, "d. 161-170")
    if iv and g in GENERATION_DEATHS and lineage < 5:
        lo, hi = GENERATION_DEATHS[g]
        if iv[1] < lo - 10 or iv[0] > hi + 10:
            return f"dictionary death {iv[0]}-{iv[1]} impossible for generation {g}"
    return None


class ArIndex:
    def __init__(self, ar: list[dict]):
        self.rows = {r["ar_id"]: r for r in ar}
        self.by_key: dict[tuple, set[int]] = defaultdict(set)
        self.tokens: dict[int, set[str]] = {}
        self.forms: dict[int, list[list[str]]] = {}
        self.places: dict[int, set[str]] = {}
        for r in ar:
            forms = [name_tokens(r["name"])] + [name_tokens(v) for v in r["variants"]]
            if r.get("fame"):
                forms.append(name_tokens(r["fame"]))
            self.forms[r["ar_id"]] = forms
            toks: set[str] = set()
            for f in forms:
                toks |= {t for t in f if t != "بن"}
                key = block_key(f)
                if key:
                    self.by_key[key].add(r["ar_id"])
            toks |= {fold(n) for n in r.get("nisbas", [])}
            self.tokens[r["ar_id"]] = toks
            self.places[r["ar_id"]] = {fold(c) for c in r["lived"] + r["died_in"]}

    def candidates(self, sh: dict) -> set[int]:
        out: set[int] = set()
        for name in (sh.get("name_ar"), sh.get("popular_name")):
            key = block_key(name_tokens(name))
            if key:
                out |= self.by_key.get(key, set())
        return out


def attribute_score(sh: dict, ar: dict, idx: ArIndex) -> tuple[float, dict]:
    why: dict[str, float] = {}
    full = name_tokens(sh.get("name_ar"))
    best_prefix = max((prefix_len(full, f) for f in idx.forms[ar["ar_id"]]), default=0)
    if best_prefix >= 3:
        why["lineage"] = min(best_prefix, 11) * 1.0

    pop = content_tokens(sh.get("popular_name")) | {fold(x) for x in (sh.get("lineage") or "").split(",") if x.strip()}
    if pop:
        overlap = len(pop & idx.tokens[ar["ar_id"]]) / len(pop)
        why["popular_name"] = round(4.0 * overlap, 2)

    d1 = sh.get("death_year")
    gap = death_gap(d1, ar)
    if gap is not None:
        # the same year as one the dictionary states (its display year, or an end of its range of
        # opinions) is as strong as before; merely falling inside a wide range is weaker
        stated = {ar.get("death_year"), ar.get("death_min"), ar.get("death_max")} - {None}
        iv = death_interval(ar)
        exact = d1 in stated or (iv is not None and iv[1] - iv[0] <= 3)
        why["death_year"] = (6.0 if exact else 3.0) if gap == 0 else 3.0 if gap <= 3 else 0.0

    g1, g2 = sh.get("generation"), ar.get("tabaqa")
    if g1 and g2:
        gap = abs(g1 - g2)
        why["generation"] = 2.0 if gap == 0 else 1.0 if gap == 1 else 0.0 if gap == 2 else -3.0

    if sh.get("teknonym") and ar.get("kunya") and fold(sh["teknonym"]) == fold(ar["kunya"]):
        why["kunya"] = 1.5

    places = split_multi(sh.get("residence")) | split_multi(sh.get("death_place"))
    common = places & idx.places[ar["ar_id"]]
    if common:
        why["places"] = min(len(common), 2) * 1.0

    return sum(why.values()), why


def display_names(sh_rows: list[dict], links: dict[str, dict], ar_rows: dict[int, dict]) -> dict[str, dict]:
    """name_en / name_en_exact / name_en_disambig for every narrator."""
    people, out = [], {}
    for sh in sh_rows:
        name_ar = NAME_FIXES.get(sh["id"]) or sh.get("popular_name") or sh.get("name_ar")
        en, exact = transliterate(name_ar)
        ar_id = links[sh["id"]].get("ar_id")
        death = sh.get("death_year")
        if death is None and ar_id is not None:
            death = ar_rows[ar_id].get("death_year")
        out[sh["id"]] = {"name_en": en or None, "name_en_exact": exact if en else None, "name_en_disambig": None}
        if sh["id"] in NAME_FIXES:
            out[sh["id"]]["name_ar_fix"] = NAME_FIXES[sh["id"]]
        people.append({"id": sh["id"], "name_en": en, "generation": sh.get("generation"), "death_year": death,
                       "teknonym": sh.get("teknonym"), "lineage": sh.get("lineage")})
    for pid, label in disambiguators(people).items():
        out[pid]["name_en_disambig"] = label
    return out


def main() -> int:
    sh_rows = load("narrators_sh.jsonl")
    ar_rows = load("narrators_ar.jsonl")
    chains = load("chains.jsonl")
    idx = ArIndex(ar_rows)
    previous = {}
    if (DERIVED / "narrator_links.jsonl").exists():
        previous = {r["sh_id"]: r.get("ar_id") for r in load("narrator_links.jsonl")}

    # chain neighbours (teacher above, student below) for every narrator
    neighbours: dict[str, set[str]] = defaultdict(set)
    by_hadith: dict[str, list[str]] = defaultdict(list)
    for r in chains:
        by_hadith[r["hadith"]].append(r["narrator"])
    for seq in by_hadith.values():
        for a, b in zip(seq, seq[1:]):
            if a != b:
                neighbours[a].add(b)
                neighbours[b].add(a)

    # ---- pass 1
    scored: dict[str, list[tuple[float, int, dict]]] = {}
    vetoed: dict[str, list[dict]] = defaultdict(list)
    for sh in sh_rows:
        cands = []
        for ar_id in idx.candidates(sh):
            s, why = attribute_score(sh, idx.rows[ar_id], idx)
            why_not = veto(sh, idx.rows[ar_id], int(why.get("lineage", 0)))
            if why_not:
                vetoed[sh["id"]].append({"ar_id": ar_id, "why": why_not})
                continue
            cands.append((s, ar_id, why))
        cands.sort(key=lambda c: -c[0])
        scored[sh["id"]] = cands

    def decide(cands):
        if not cands:
            return None
        s1 = cands[0][0]
        s2 = cands[1][0] if len(cands) > 1 else 0.0
        if s1 >= ACCEPT_SCORE and s1 - s2 >= ACCEPT_MARGIN:
            return cands[0]
        return None

    pass1 = {k: decide(v) for k, v in scored.items()}
    anchor = {k: v[1] for k, v in pass1.items() if v}

    # ---- pass 2: neighbours in the chain graph vote for candidates
    final = {}
    for sh in sh_rows:
        cands = []
        for s, ar_id, why in scored[sh["id"]]:
            ar = idx.rows[ar_id]
            linked = set(ar["teachers"]) | set(ar["students"])
            votes = sum(1 for n in neighbours[sh["id"]] if anchor.get(n) in linked)
            why = dict(why)
            if votes:
                why["graph"] = min(votes, 4) * 2.0
            cands.append((s + why.get("graph", 0.0), ar_id, why))
        cands.sort(key=lambda c: -c[0])
        final[sh["id"]] = (cands, decide(cands))

    records = {}
    stats = Counter()
    for sh in sh_rows:
        cands, chosen = final[sh["id"]]
        if chosen:
            s1, ar_id, why = chosen
            margin = s1 - (cands[1][0] if len(cands) > 1 else 0.0)
            conf = "high" if s1 >= HIGH_SCORE and margin >= HIGH_MARGIN else "medium"
            stats[conf] += 1
            if "graph" in why:
                stats["graph_supported"] += 1
            rec = {"sh_id": sh["id"], "ar_id": ar_id, "confidence": conf, "score": round(s1, 2),
                   "margin": round(margin, 2), "evidence": why, "candidates": len(cands)}
        else:
            stats["no_candidate" if not cands else "ambiguous"] += 1
            rec = {"sh_id": sh["id"], "ar_id": None, "confidence": "none",
                   "best": [{"ar_id": c[1], "score": round(c[0], 2)} for c in cands[:3]]}
        if vetoed.get(sh["id"]):
            rec["vetoed"] = vetoed[sh["id"]][:5]
        records[sh["id"]] = rec
    names = display_names(sh_rows, records, idx.rows)
    out = DERIVED / "narrator_links.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for sh in sh_rows:
            rec = {**records[sh["id"]], **names[sh["id"]]}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # how much of the *chain traffic* is covered by a linked narrator
    linked = {k for k, (c, ch) in final.items() if ch}
    traffic = Counter(r["narrator"] for r in chains)
    covered = sum(n for k, n in traffic.items() if k in linked)
    multi = Counter(ch[1] for c, ch in final.values() if ch)
    print(f"links: {dict(stats)} of {len(sh_rows)} narrators")
    print(f"pass-1 anchors: {len(anchor)}; chain positions covered by a link: {covered / sum(traffic.values()):.1%}")
    print(f"dictionary entries claimed by >1 narrator: {sum(1 for v in multi.values() if v > 1)}")
    print(f"candidates vetoed: {sum(len(v) for v in vetoed.values())} "
          f"({Counter(v['why'].split(' ')[0] for vs in vetoed.values() for v in vs)})")
    if previous:
        now = {k: r["ar_id"] for k, r in records.items()}
        changed = Counter("unchanged" if previous.get(k) == v else
                          "newly linked" if previous.get(k) is None else
                          "unlinked" if v is None else "relinked" for k, v in now.items())
        print(f"links compared with the previous run: {dict(changed)}")
    print(f"display names: {sum(1 for n in names.values() if n['name_en_exact'] is False)} approximate, "
          f"{sum(1 for n in names.values() if n['name_en_disambig'])} disambiguated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
