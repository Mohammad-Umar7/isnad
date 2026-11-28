"""Step 3: link SemanticHadith narrators to AR-Sanad narrators.

The two sources describe the same people with no shared identifier, so every
grade ISNAD shows depends on this step. It runs in two passes and records how
and how confidently each link was made (data/derived/narrator_links.jsonl).

Pass 1 - attributes. Candidates share the first three name tokens
("Yahya ibn Sa'id"). Each candidate is scored on:
  * length of the shared lineage (nasab) prefix of the full names
  * overlap of the popular name with the candidate's name variants
  * death year (agreement is strong evidence, a wide gap rules a pair out)
  * generation (SemanticHadith) vs Ibn Hajar's tabaqa
  * kunya, nisbas and cities in common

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
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from isnad.arabic import content_tokens, fold, name_tokens  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"

ACCEPT_SCORE = 9.0
ACCEPT_MARGIN = 3.0
HIGH_SCORE = 15.0
HIGH_MARGIN = 6.0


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

    d1, d2 = sh.get("death_year"), ar.get("death_year")
    if d1 and d2:
        gap = abs(d1 - d2)
        why["death_year"] = 6.0 if gap == 0 else 3.0 if gap <= 3 else 0.0 if gap <= 15 else -8.0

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


def main() -> int:
    sh_rows = load("narrators_sh.jsonl")
    ar_rows = load("narrators_ar.jsonl")
    chains = load("chains.jsonl")
    idx = ArIndex(ar_rows)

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
    for sh in sh_rows:
        cands = []
        for ar_id in idx.candidates(sh):
            s, why = attribute_score(sh, idx.rows[ar_id], idx)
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

    out = DERIVED / "narrator_links.jsonl"
    stats = Counter()
    with out.open("w", encoding="utf-8") as f:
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
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # how much of the *chain traffic* is covered by a linked narrator
    linked = {k for k, (c, ch) in final.items() if ch}
    traffic = Counter(r["narrator"] for r in chains)
    covered = sum(n for k, n in traffic.items() if k in linked)
    multi = Counter(ch[1] for c, ch in final.values() if ch)
    print(f"links: {dict(stats)} of {len(sh_rows)} narrators")
    print(f"pass-1 anchors: {len(anchor)}; chain positions covered by a link: {covered / sum(traffic.values()):.1%}")
    print(f"dictionary entries claimed by >1 narrator: {sum(1 for v in multi.values() if v > 1)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
