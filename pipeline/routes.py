"""Step 5: turn each recorded chain into transmission hops, re-splitting
chains that the source flattened.

Compilers often give several routes for one report in a single isnad, joined
by the tahwil marker (ح): "Abu Bakr ibn Abi Shayba told us, from Yazid ibn
Harun; *ha*, and Muhammad ibn Rumh told us, from al-Layth; both from Yahya
ibn Sa'id ...". SemanticHadith stores such an isnad as one linear sequence,
which would invent hops that never happened (al-Layth -> Yazid ibn Harun).

We repair this with two pieces of evidence:

1. Generation order. Along a genuine route each transmitter belongs to the
   same or a later generation than his teacher. A step *back* in generation
   marks the start of another route. We split on any step back when the text
   carries the tahwil marker, and on steps back of two or more generations
   otherwise (one-generation steps back also occur in genuine chains through
   data noise, so they are left alone).
2. Biographical teacher lists. A new route must attach to someone on the
   shared trunk. We attach it to the deepest trunk narrator whom the
   dictionaries list as a teacher of the route's first transmitter, and fall
   back to the deepest trunk narrator of an earlier generation.

Every hop records whether it came from a reconstructed route, so nothing
downstream can mistake a repair for the source's own data.

Output: data/derived/hops.jsonl with one row per hop:
  {hadith, route, pos, teacher, student, reconstructed}
where student is the compiler (e.g. "COMPILER:SB") for each route's last hop.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from isnad.arabic import fold  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"


def load(name):
    with (DERIVED / name).open(encoding="utf-8") as f:
        return [json.loads(l) for l in f]


def has_tahwil(text_ar: str | None) -> bool:
    t = " " + fold(text_ar) + " "
    return " ح " in t or " ح و" in t


class Attestation:
    """Is narrator `t` listed as a teacher of narrator `s` (or `s` as a
    student of `t`) in the biographical dictionary?"""

    def __init__(self, links, ar_rows):
        self.ar_of = {l["sh_id"]: l["ar_id"] for l in links if l["ar_id"] is not None}
        self.teachers = {r["ar_id"]: set(r["teachers"]) for r in ar_rows}
        self.students = {r["ar_id"]: set(r["students"]) for r in ar_rows}

    def __call__(self, teacher: str, student: str) -> bool:
        a, b = self.ar_of.get(teacher), self.ar_of.get(student)
        if a is None or b is None:
            return False
        return a in self.teachers.get(b, ()) or b in self.students.get(a, ())


def split_routes(seq, gens, attested, marker):
    """Return (trunk, [(attach_index, segment), ...]).

    trunk: narrators shared by every route, root first.
    segments: each continues from trunk[attach_index] down to the compiler.
    """
    n = len(seq)
    breaks = []
    for i in range(1, n):
        a, b = gens[i - 1], gens[i]
        if a and b and b < a and (marker or a - b >= 2):
            breaks.append(i)
    if not breaks or breaks[0] < 2:
        return seq, []

    first = breaks[0]
    head = seq[first]

    def attach(prefix_len: int, head_idx: int) -> int:
        h = seq[head_idx]
        for j in range(prefix_len - 1, -1, -1):
            if attested(seq[j], h):
                return j
        hg = gens[head_idx]
        for j in range(prefix_len - 1, -1, -1):
            if gens[j] and hg and gens[j] < hg:
                return j
        return prefix_len - 1

    # The trunk must leave at least one narrator for the first route. Among
    # trunk narrators attested as teachers of the second route's first
    # transmitter, prefer the one that makes the two routes most alike in
    # length: parallel routes from one pivot span the same century to the
    # compiler, so they rarely differ by more than a hop.
    second_end = breaks[1] if len(breaks) > 1 else n
    second_len = second_end - first
    options = [j for j in range(first - 1) if attested(seq[j], head)]
    repeat = seq.index(head) if head in seq[: first - 1] else None
    if repeat is not None:
        # The new route opens by naming someone already on the chain ("Qutayba
        # from al-Layth; ha; Ibn Rumh from al-Layth from Nafi' ..."): the
        # routes converge on that narrator, so the trunk ends there.
        pivot = repeat
    elif options:
        pivot = min(options, key=lambda j: (abs((first - 1 - j) - second_len), -j))
    else:
        # no biographical evidence: the deepest trunk narrator of an earlier
        # generation than the new route's first transmitter
        pivot = attach(first - 1, first)
    trunk = seq[: pivot + 1]
    bounds = [pivot + 1] + breaks + [n]
    segments = []
    for k in range(len(bounds) - 1):
        lo, hi = bounds[k], bounds[k + 1]
        if lo >= hi:
            continue
        seg = seq[lo:hi]
        if k > 0 and seg[0] in trunk:
            # a repeated mention of a trunk narrator: continue from him
            at = trunk.index(seg[0])
            seg = seg[1:]
            if not seg:
                continue
        else:
            at = pivot if k == 0 else attach(len(trunk), lo)
        segments.append((at, seg))
    del head
    return trunk, segments


def main() -> int:
    hadith = {h["id"]: h for h in load("hadith.jsonl")}
    chains = defaultdict(list)
    for r in load("chains.jsonl"):
        chains[r["hadith"]].append(r["narrator"])
    gen = {n["id"]: n["generation"] for n in load("narrators_sh.jsonl")}
    attested = Attestation(load("narrator_links.jsonl"), load("narrators_ar.jsonl"))

    stats = Counter()
    out = (DERIVED / "hops.jsonl").open("w", encoding="utf-8")
    for hid, seq in chains.items():
        h = hadith[hid]
        compiler = "COMPILER:" + h["collection"]
        # drop immediate repeats ("from his father, from his father" is
        # fine, but the same id twice in a row is a tagging artefact)
        seq = [x for i, x in enumerate(seq) if i == 0 or x != seq[i - 1]]
        gens = [gen.get(x) for x in seq]
        marker = has_tahwil(h["text_ar"])
        trunk, segments = split_routes(seq, gens, attested, marker)

        def emit(route, pos, t, s, recon):
            out.write(json.dumps({"hadith": hid, "route": route, "pos": pos, "teacher": t,
                                  "student": s, "reconstructed": recon}) + "\n")

        if not segments:
            for i in range(len(seq) - 1):
                emit(0, i, seq[i], seq[i + 1], False)
            if seq:
                emit(0, len(seq) - 1, seq[-1], compiler, False)
            stats["linear"] += 1
            continue

        stats["split"] += 1
        stats["routes"] += len(segments)
        for i in range(len(trunk) - 1):
            emit(0, i, trunk[i], trunk[i + 1], False)
        for r, (at, seg) in enumerate(segments):
            pos = at
            emit(r, pos, trunk[at], seg[0], True)
            for i in range(len(seg) - 1):
                pos += 1
                emit(r, pos, seg[i], seg[i + 1], True)
            emit(r, pos + 1, seg[-1], compiler, True)
    out.close()
    print(f"chains: {stats['linear']:,} linear, {stats['split']:,} re-split into {stats['routes']:,} routes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
