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
Each route carries its full set of hops (the shared trunk is repeated under
every route id), so route ids identify complete recorded routes.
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

        if segments:
            stats["split"] += 1
            # every route complete: its share of the trunk, then its own branch
            routes = [(trunk[: at + 1] + seg, True) for at, seg in segments]
        else:
            stats["linear"] += 1
            routes = [(seq, False)] if seq else []
        routes = normalise_routes([r for r, _ in routes])
        stats["routes"] += len(routes)

        # Every route is emitted complete, shared trunk included, under its own
        # route id, so a query that follows one route id walks exactly one
        # recorded route and can never splice two branches together.
        for r, (path, recon) in enumerate(routes):
            for i in range(len(path) - 1):
                out.write(json.dumps({"hadith": hid, "route": r, "pos": i, "teacher": path[i],
                                      "student": path[i + 1], "reconstructed": recon}) + "\n")
            out.write(json.dumps({"hadith": hid, "route": r, "pos": len(path) - 1, "teacher": path[-1],
                                  "student": compiler, "reconstructed": recon}) + "\n")
    out.close()
    print(f"chains: {stats['linear']:,} linear, {stats['split']:,} re-split; {stats['routes']:,} routes "
          f"({NORMALISED['loops']} loops cut, {NORMALISED['rooted']} partial routes given their root)")
    return 0


NORMALISED = Counter()


def normalise_routes(routes: list[list[str]]) -> list[tuple[list[str], bool]]:
    """Make every route a simple path that ends at the compiler.

    * Loops: the source sometimes prepends narrators the compiler mentions
      *after* the text as corroboration ("Salih, Yunus and Ma'mar followed
      him from al-Zuhri"), so a narrator appears twice in one route. The
      route continues after the narrator's first appearance; we repeat that
      until no narrator repeats.
    * Partial routes: a route that starts mid-chain (at a narrator another
      route reaches later) is a corroboration of that narrator; it inherits
      the longer route's prefix up to that narrator, when that keeps the
      route simple. A report whose routes start at different Companions
      keeps them: each route has its own root (ROOT {route}).
    Each entry carries its 'reconstructed' flag: False only for a single
    route used exactly in the source's order."""
    out = []
    for path in routes:
        changed = False
        while True:
            seen, repeat = set(), None
            for n in path:
                if n in seen:
                    repeat = n
                    break
                seen.add(n)
            if repeat is None:
                break
            path = path[path.index(repeat) + 1:]
            changed = True
        if changed:
            NORMALISED["loops"] += 1
        out.append((path, changed))
    longest = max((p for p, _ in out), key=len, default=[])
    fixed = []
    for path, changed in out:
        recon = len(routes) > 1 or changed
        if path and longest and path[0] != longest[0] and path[0] in longest:
            k = longest.index(path[0])
            candidate = longest[:k] + path
            if len(set(candidate)) == len(candidate):
                path = candidate
                NORMALISED["rooted"] += 1
                recon = True
        fixed.append((path, recon))
    return [x for x in fixed if x[0]]


if __name__ == "__main__":
    sys.exit(main())
