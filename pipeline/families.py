"""Step 4: find parallel versions of the same report across all six books.

SemanticHadith links similar reports only *inside* a collection. To study how
one report was transmitted we need its versions in every collection, so we
compare the matn of every report with every other report that shares rare
shingles with it (an inverted index keeps this to seconds, not a 34K x 34K
loop).

Two reports are PARALLEL when their matns share at least MIN_CONTAINMENT of
the shorter text's shingles and at least MIN_SHARED shingles in absolute
terms. Each pair keeps its score, so the graph can say *how* similar two
versions are. A report family is a connected component of PARALLEL links,
plus the collection's own "strongly similar" links. Components that grow
past MAX_FAMILY are split back to their strongest links, because a giant
component means a common formula, not one report.

Outputs: data/derived/matn.jsonl, parallels.jsonl, families.jsonl
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from isnad.matn import containment, extract_matn, jaccard, shingles  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"

MIN_CONTAINMENT = 0.55
MIN_SHARED = 6
MAX_POSTING = 60  # shingles found in more reports than this are formulas
MAX_FAMILY = 60


class DSU:
    def __init__(self):
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def main() -> int:
    hadith = [json.loads(l) for l in (DERIVED / "hadith.jsonl").open(encoding="utf-8")]
    by_id = {h["id"]: h for h in hadith}

    matn = {h["id"]: extract_matn(h["text_ar"]) for h in hadith}
    sh = {k: shingles(v) for k, v in matn.items()}

    postings: dict[tuple, list[str]] = defaultdict(list)
    for hid, s in sh.items():
        for g in s:
            postings[g].append(hid)

    pairs: dict[tuple[str, str], int] = Counter()
    for g, ids in postings.items():
        if len(ids) < 2 or len(ids) > MAX_POSTING:
            continue
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = (ids[i], ids[j]) if ids[i] < ids[j] else (ids[j], ids[i])
                pairs[(a, b)] += 1

    parallels = []
    for (a, b), shared in pairs.items():
        if shared < MIN_SHARED:
            continue
        c = containment(sh[a], sh[b])
        if c < MIN_CONTAINMENT:
            continue
        parallels.append({"a": a, "b": b, "shared": shared, "containment": round(c, 3),
                          "jaccard": round(jaccard(sh[a], sh[b]), 3),
                          "cross": by_id[a]["collection"] != by_id[b]["collection"]})

    # collection-internal curated links count as parallels too
    curated = 0
    known = {(p["a"], p["b"]) for p in parallels}
    for h in hadith:
        for o in h["strongly_similar"]:
            if o == h["id"] or o not in by_id:
                continue
            a, b = sorted((h["id"], o))
            if (a, b) not in known:
                known.add((a, b))
                c = containment(sh[a], sh[b])
                parallels.append({"a": a, "b": b, "shared": len(sh[a] & sh[b]), "containment": round(c, 3),
                                  "jaccard": round(jaccard(sh[a], sh[b]), 3), "cross": False, "curated": True})
                curated += 1

    def components(edges):
        dsu = DSU()
        for p in edges:
            dsu.union(p["a"], p["b"])
        comp = defaultdict(list)
        for x in list(dsu.parent):
            comp[dsu.find(x)].append(x)
        return list(comp.values())

    fams = []
    edges = sorted(parallels, key=lambda p: -p["containment"])
    pending = [(components(edges), edges)]
    while pending:
        comps, eset = pending.pop()
        for comp in comps:
            if len(comp) <= MAX_FAMILY:
                fams.append(sorted(comp))
                continue
            members = set(comp)
            sub = [p for p in eset if p["a"] in members and p["b"] in members]
            cut = sorted({p["containment"] for p in sub})
            # raise the threshold to the next distinct score and retry
            nxt = cut[1] if len(cut) > 1 else 1.01
            sub = [p for p in sub if p["containment"] >= nxt]
            left = members - {x for p in sub for x in (p["a"], p["b"])}
            fams.extend([[x] for x in sorted(left)])
            pending.append((components(sub), sub))

    order = {"SB": 1, "SM": 2, "SD": 3, "JT": 4, "SN": 5, "IM": 6}

    def canonical(hid: str) -> tuple[int, int]:
        h = by_id[hid]
        return order[h["collection"]], h["seq"]

    fam_of = {}
    fam_rows = []
    for members in sorted((sorted(m, key=canonical) for m in fams), key=lambda m: canonical(m[0])):
        if len(members) < 2:
            continue
        fid = "F-" + members[0]  # named after its first version in canonical book order
        for m in members:
            fam_of[m] = fid
        colls = sorted({by_id[m]["collection"] for m in members})
        fam_rows.append({"id": fid, "members": members, "size": len(members), "collections": colls})

    kept = [p for p in parallels if fam_of.get(p["a"]) and fam_of.get(p["a"]) == fam_of.get(p["b"])]

    with (DERIVED / "matn.jsonl").open("w", encoding="utf-8") as f:
        for h in hadith:
            f.write(json.dumps({"id": h["id"], "matn_ar": matn[h["id"]], "family": fam_of.get(h["id"])}, ensure_ascii=False) + "\n")
    with (DERIVED / "parallels.jsonl").open("w", encoding="utf-8") as f:
        for p in kept:
            f.write(json.dumps(p) + "\n")
    with (DERIVED / "families.jsonl").open("w", encoding="utf-8") as f:
        for r in fam_rows:
            f.write(json.dumps(r) + "\n")

    sizes = Counter(min(r["size"], 20) for r in fam_rows)
    multi = sum(1 for r in fam_rows if len(r["collections"]) > 1)
    print(f"parallel links: {len(kept):,} kept of {len(parallels):,} ({curated} curated in-collection links added)")
    print(f"families: {len(fam_rows):,}; spanning 2+ collections: {multi:,}; reports in a family: {len(fam_of):,}")
    print(f"family sizes: {dict(sorted(sizes.items()))}")
    f1 = fam_of.get("SB-HD0001")
    if f1:
        row = next(r for r in fam_rows if r["id"] == f1)
        print(f"Bukhari 1 family {f1}: {row['size']} versions in {row['collections']}: {row['members']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
