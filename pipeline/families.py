"""Step 4: find parallel versions of the same report across all six books.

SemanticHadith links similar reports only *inside* a collection. To study how
one report was transmitted we need its versions in every collection, so we
compare the matn of every report with every other report that shares rare
shingles with it (an inverted index keeps this to seconds, not a 34K x 34K
loop).

A report FAMILY means "versions of the same report", not "reports on the same
topic". The rules that keep it that way:

1. Only real wording is compared. A record whose text is only a chain, or
   only points back to an earlier record ("bi-hadha al-isnad", "mithlahu",
   "nahwahu", "bi-ma'nahu", "fa-dhakara al-hadith"), has no matn of its own
   (`isnad.matn.split_matn` gives the reason) and never makes a parallel link.
2. Stock formulae (the sermon opening, "amma ba'd", "Allahumma inni a'udhu
   bika min", "wa-lladhi nafsi bi-yadihi", the salawat ...) are stop-shingles,
   and shingles found in more than MAX_POSTING reports are ignored.
3. Two reports are PARALLEL when they share at least MIN_SHARED rare shingles
   and the shorter text has at least MIN_CONTAINMENT of its shingles in the
   longer one (or, for two long retellings, LONG_SHARED rare shingles and
   LONG_JACCARD of their joint wording). When both chains name a Companion
   and they name different ones, the bar is OTHER_COMPANION containment with
   OTHER_JACCARD (one saying in near-identical words), so separate reports
   of one event from different Companions stay apart. The collection's own
   "strongly similar" links count only when the wording backs them
   (CURATED_MIN).
4. Families are built by average-linkage clustering (two groups merge only
   if the mean overlap over all their member pairs, counting pairs that do
   not overlap as 0, is at least AVG_LINK), so one bridging text cannot chain
   different reports into a giant component. Afterwards every member must be
   PARALLEL to at least one other member and overlap the family's medoid, or
   at least half of the other members, by MEMBER_MIN; a member that does not
   is taken out (and may form a family with others taken out).
5. A cross-reference record joins the family of the record it points back
   to: the nearest earlier record in the same chapter that has a matn, and
   only if that record's chain contains the narrator where the
   cross-reference converges (one of the two narrators nearest the Prophet
   in its own chain). If the record pointed to has no family yet, the two
   form one. Otherwise the cross-reference stays outside every family.
   (Muslim 4928, "bi-isnad Malik wa-ma'na hadithihi" after Muslim 4927,
   joins the family of Bukhari 1 this way.)

Inputs: data/derived/hadith.jsonl, chains.jsonl, narrators_sh.jsonl
Outputs: data/derived/
  matn.jsonl       id, matn_ar (display text, "" when none), matn_start /
                   matn_end (offsets into isnad.matn.normalise_text(text_ar),
                   -1 when none), matn_fold (folded text for matching and
                   search), no_matn (None, "cross_reference", "isnad_only" or
                   "empty"), refers_to (the record a cross-reference points
                   back to), family
  parallels.jsonl  a, b, shared, containment, jaccard, cross (+ curated)
  families.jsonl   id, members, size, collections, companions (number of
                   distinct Companions named in the members' chains),
                   attached (members that joined through their back-reference)
"""

from __future__ import annotations

import heapq
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from isnad.arabic import fold  # noqa: E402
from isnad.matn import fold_matn, jaccard, shingles, split_matn  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"

MIN_CONTAINMENT = 0.55
MIN_SHARED = 6
LONG_SHARED = 20       # two long texts sharing this many rare shingles ...
LONG_JACCARD = 0.25    # ... and this much of their joint wording are parallel too
MIN_WORDS = 6          # shorter matns are not compared at all
OTHER_COMPANION = 0.8  # containment needed when the two chains name different Companions,
OTHER_JACCARD = 0.5    # and the two texts must be of similar extent (one saying, not a
                       # long sermon that happens to contain it)
CURATED_MIN = 0.45     # a curated in-collection link needs this much shared wording
MAX_POSTING = 60       # shingles found in more reports than this are formulas
SIM_FLOOR = 0.3        # weaker overlaps count as 0 when clustering
MIN_CANDIDATE = 3      # rare shingles two reports must share to be compared at all
AVG_LINK = 0.3         # average-linkage threshold for merging two groups
MEMBER_MIN = 0.35      # a member's overlap with the medoid or with half the family
XREF_LOOKBACK = 8      # how far back a cross-reference may point

# Phrases that recur across different reports. Every 3-word shingle inside
# one of them is ignored when matching.
FORMULAS = [
    "فحمد الله واثني عليه بما هو اهله ثم قال اما بعد",
    "فحمد الله واثني عليه ثم قال اما بعد",
    "حمد الله واثني عليه بما هو له اهل",
    "فحمد الله واثني عليه بما هو له اهل",
    "اما بعد فان خير الحديث كتاب الله وخير الهدي هدي محمد وشر الامور محدثاتها وكل بدعه ضلاله",
    "ان الحمد لله نحمده ونستعينه ونستغفره ونعوذ بالله من شرور انفسنا ومن سييات اعمالنا",
    "الحمد لله نحمده ونستعينه ونعوذ به من شرور انفسنا",
    "من يهده الله فلا مضل له ومن يضلل فلا هادي له",
    "اللهم اني اعوذ بك من",
    "اللهم اني اسالك",
    "اعوذ بالله من الشيطان الرجيم",
    "والذي نفسي بيده",
    "والذي نفس محمد بيده",
    "والذي نفسي بيده لو",
    "صلي الله عليه وسلم",
    "عليه الصلاه والسلام",
    "رضي الله عنه",
    "رضي الله عنها",
    "رضي الله عنهما",
    "رضي الله عنهم",
    "قال رسول الله",
    "سمعت رسول الله",
    "ان رسول الله",
    "ان النبي",
    "عن النبي",
    "يا رسول الله",
    "الله ورسوله اعلم",
    "بابي انت وامي",
    "لا اله الا الله وحده لا شريك له له الملك وله الحمد وهو علي كل شيء قدير",
    "لا اله الا الله وحده لا شريك له",
    "اشهد ان لا اله الا الله وحده لا شريك له واشهد ان محمدا عبده ورسوله",
    "اشهد ان لا اله الا الله واشهد ان محمدا رسول الله",
    "اشهد ان لا اله الا الله وان محمدا رسول الله",
    "من كان يومن بالله واليوم الاخر",
    "لا يحل لامري يومن بالله واليوم الاخر",
    "بسم الله الرحمن الرحيم",
    "انا لله وانا اليه راجعون",
    "سمع الله لمن حمده ربنا ولك الحمد",
    "سبحان الله والحمد لله ولا اله الا الله والله اكبر",
    "لا حول ولا قوه الا بالله",
    "استغفر الله واتوب اليه",
    "السلام عليكم ورحمه الله وبركاته",
    "فانطلقنا حتي اتينا",
    "ثم قال يا ايها الناس",
    "يا ايها الناس",
    "يا ايها الذين امنوا",
]


def load(name: str) -> list[dict]:
    with (DERIVED / name).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def stop_shingles() -> set[tuple[str, ...]]:
    out = set()
    for phrase in FORMULAS:
        w = fold(phrase).split()
        for i in range(len(w) - 2):
            out.add(tuple(w[i:i + 3]))
    return out


def average_linkage(nodes: list[str], sim: dict[str, dict[str, float]], threshold: float) -> list[set[str]]:
    """Sparse average-linkage clustering: merge the two groups with the
    highest mean pairwise similarity (pairs without a link count as 0) until
    no pair of groups reaches `threshold`."""
    members = {x: {x} for x in nodes}
    weight: dict[str, dict[str, float]] = {x: {} for x in nodes}
    for a in nodes:
        for b, s in sim.get(a, {}).items():
            if b in weight and a < b:
                weight[a][b] = weight[b][a] = s
    heap = []
    for a in nodes:
        for b, w in weight[a].items():
            if a < b and w >= threshold:
                heap.append((-w, a, b, 1, 1))
    heapq.heapify(heap)
    while heap:
        negavg, a, b, sa, sb = heapq.heappop(heap)
        if a not in members or b not in members:
            continue
        if len(members[a]) != sa or len(members[b]) != sb:
            continue  # stale entry
        keep, gone = (a, b) if a < b else (b, a)
        members[keep] |= members.pop(gone)
        wg = weight.pop(gone)
        for c, w in wg.items():
            if c == keep:
                continue
            weight[c].pop(gone, None)
            weight[keep][c] = weight[keep].get(c, 0.0) + w
            weight[c][keep] = weight[keep][c]
        weight[keep].pop(gone, None)
        n_keep = len(members[keep])
        for c, w in weight[keep].items():
            avg = w / (n_keep * len(members[c]))
            if avg >= threshold:
                x, y = (keep, c) if keep < c else (c, keep)
                heapq.heappush(heap, (-avg, x, y, len(members[x]), len(members[y])))
    return list(members.values())


def membership_check(group: set[str], sim: dict[str, dict[str, float]]) -> tuple[set[str], set[str]]:
    """Keep members that overlap the medoid, or at least half of the other
    members, by MEMBER_MIN, and are PARALLEL (MIN_CONTAINMENT) to at least
    one other member. Returns (kept, dropped)."""
    group = set(group)
    dropped: set[str] = set()
    while len(group) >= 2:
        medoid = max(sorted(group), key=lambda m: sum(sim[m].get(o, 0.0) for o in group if o != m))
        bad = set()
        for m in group:
            others = [o for o in group if o != m]
            close = sum(1 for o in others if sim[m].get(o, 0.0) >= MEMBER_MIN)
            parallel = any(sim[m].get(o, 0.0) >= MIN_CONTAINMENT for o in others)
            central = m == medoid or sim[m].get(medoid, 0.0) >= MEMBER_MIN or close * 2 >= len(others)
            if not (parallel and central):
                bad.add(m)
        if not bad:
            break
        group -= bad
        dropped |= bad
    if len(group) < 2:
        dropped |= group
        group = set()
    return group, dropped


def main() -> int:
    hadith = load("hadith.jsonl")
    by_id = {h["id"]: h for h in hadith}
    narrators = {r["id"]: r for r in load("narrators_sh.jsonl")}
    chain: dict[str, list[str]] = defaultdict(list)
    for r in sorted(load("chains.jsonl"), key=lambda r: (r["hadith"], r["pos"])):
        chain[r["hadith"]].append(r["narrator"])   # pos 0 is nearest the Prophet
    companions = {hid: frozenset(n for n in c if (narrators.get(n) or {}).get("generation") == 1)
                  for hid, c in chain.items()}
    names = set()
    for r in narrators.values():
        for k in ("name_ar", "popular_name", "teknonym", "title"):
            names.update(fold(r.get(k)).split())

    # 1. matn of every report ----------------------------------------------
    split = {h["id"]: split_matn(h["text_ar"], names) for h in hadith}
    stop = stop_shingles()
    sh: dict[str, set] = {}
    for hid, m in split.items():
        if m.reason is None and len(fold_matn(m.matn).split()) >= MIN_WORDS:
            sh[hid] = shingles(m.matn) - stop
    no_matn = Counter(m.reason for m in split.values() if m.reason)

    # 2. candidate pairs through rare shingles ------------------------------
    postings: dict[tuple, list[str]] = defaultdict(list)
    for hid in sorted(sh):
        for g in sh[hid]:
            postings[g].append(hid)
    pairs: Counter = Counter()
    for g, ids in postings.items():
        if len(ids) < 2 or len(ids) > MAX_POSTING:
            continue
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                pairs[(ids[i], ids[j])] += 1

    def other_companions(a: str, b: str) -> bool:
        ca, cb = companions.get(a, frozenset()), companions.get(b, frozenset())
        return bool(ca and cb and not (ca & cb))

    def link(a: str, b: str, shared: int, curated: bool = False) -> dict | None:
        inter = len(sh[a] & sh[b])
        c = inter / min(len(sh[a]), len(sh[b])) if sh[a] and sh[b] else 0.0
        jac = jaccard(sh[a], sh[b])
        need = CURATED_MIN if curated else MIN_CONTAINMENT
        if other_companions(a, b):
            need = OTHER_COMPANION
            if jac < OTHER_JACCARD:
                return None
        elif not curated and shared >= LONG_SHARED and jac >= LONG_JACCARD:
            need = 0.0   # long retellings of one report with many small differences
        if c < need or (not curated and shared < MIN_SHARED) or (curated and inter < 4):
            return None
        row = {"a": a, "b": b, "shared": inter, "containment": round(c, 3),
               "jaccard": round(jac, 3),
               "cross": by_id[a]["collection"] != by_id[b]["collection"]}
        if curated:
            row["curated"] = True
        return row

    parallels = {}
    sim: dict[str, dict[str, float]] = defaultdict(dict)
    for (a, b), shared in pairs.items():
        if shared < MIN_CANDIDATE:
            continue
        c = len(sh[a] & sh[b]) / min(len(sh[a]), len(sh[b]))
        if c >= SIM_FLOOR and not other_companions(a, b):
            sim[a][b] = sim[b][a] = round(c, 3)
        if shared >= MIN_SHARED:
            row = link(a, b, shared)
            if row:
                parallels[(a, b)] = row
    curated = 0
    for h in hadith:
        for o in h["strongly_similar"]:
            if o == h["id"] or o not in sh or h["id"] not in sh:
                continue
            a, b = sorted((h["id"], o))
            if (a, b) in parallels:
                continue
            row = link(a, b, 0, curated=True)
            if row:
                parallels[(a, b)] = row
                curated += 1
    # a parallel link is what makes two reports versions of each other; the
    # weaker overlaps in `sim` only help decide which group a report joins
    for (a, b), p in parallels.items():
        sim[a][b] = sim[b][a] = max(p["containment"], MIN_CONTAINMENT)

    # 3. chaining-resistant clustering --------------------------------------
    nodes = sorted({x for ab in parallels for x in ab})
    # weak overlaps between reports that have no parallel link at all do not matter
    for x in list(sim):
        if x not in sh:
            sim.pop(x)
    groups = []
    pending = nodes
    for _ in range(4):
        dropped_all: set[str] = set()
        for g in average_linkage(pending, sim, AVG_LINK):
            if len(g) < 2:
                continue
            kept, dropped = membership_check(g, sim)
            if len(kept) >= 2:
                groups.append(kept)
            dropped_all |= dropped
        if not dropped_all:
            break
        pending = sorted(dropped_all)   # the dropped may still form groups of their own

    # 4. cross-references join the family of the record they point back to --
    group_of = {m: i for i, g in enumerate(groups) for m in g}
    by_chapter: dict[str, list[str]] = defaultdict(list)
    for h in sorted(hadith, key=lambda h: (h["collection"], h["seq"])):
        by_chapter[(h["collection"], h["chapter"])].append(h["id"])
    position = {hid: (key, i) for key, ids in by_chapter.items() for i, hid in enumerate(ids)}
    refers_to: dict[str, str] = {}
    for hid, m in split.items():
        if m.reason != "cross_reference" or not chain.get(hid):
            continue
        key, i = position[hid]
        ids = by_chapter[key]
        meet = set(chain[hid][:2])        # where the cross-reference joins the earlier chain
        for j in range(i - 1, max(-1, i - 1 - XREF_LOOKBACK), -1):
            prev = ids[j]
            if split[prev].reason is not None:
                continue                  # another cross-reference: keep looking back
            if meet & set(chain.get(prev, ())):
                refers_to[hid] = prev
            break                         # only the nearest record with a matn counts
    for hid, prev in sorted(refers_to.items()):
        if prev in group_of:
            groups[group_of[prev]].add(hid)
        else:
            group_of[prev] = len(groups)
            groups.append({prev})
            groups[-1].add(hid)
        group_of[hid] = group_of[prev]

    # 5. write -----------------------------------------------------------------
    order = {"SB": 1, "SM": 2, "SD": 3, "JT": 4, "SN": 5, "IM": 6}

    def canonical(hid: str) -> tuple[int, int]:
        h = by_id[hid]
        return order[h["collection"]], h["seq"]

    fam_of = {}
    fam_rows = []
    for members in sorted((sorted(g, key=canonical) for g in groups if len(g) >= 2),
                          key=lambda m: canonical(m[0])):
        fid = "F-" + members[0]  # named after its first version in canonical book order
        for m in members:
            fam_of[m] = fid
        colls = sorted({by_id[m]["collection"] for m in members})
        comps = set().union(*(companions.get(m, frozenset()) for m in members))
        fam_rows.append({"id": fid, "members": members, "size": len(members), "collections": colls,
                         "companions": len(comps),
                         "attached": [m for m in members if m in refers_to]})

    kept = [p for (a, b), p in sorted(parallels.items()) if fam_of.get(a) and fam_of.get(a) == fam_of.get(b)]

    with (DERIVED / "matn.jsonl").open("w", encoding="utf-8") as f:
        for h in hadith:
            m = split[h["id"]]
            f.write(json.dumps({"id": h["id"], "matn_ar": m.matn, "matn_start": m.start, "matn_end": m.end,
                                "matn_fold": fold_matn(m.matn), "no_matn": m.reason,
                                "refers_to": refers_to.get(h["id"]), "family": fam_of.get(h["id"])},
                               ensure_ascii=False) + "\n")
    with (DERIVED / "parallels.jsonl").open("w", encoding="utf-8") as f:
        for p in kept:
            f.write(json.dumps(p) + "\n")
    with (DERIVED / "families.jsonl").open("w", encoding="utf-8") as f:
        for r in fam_rows:
            f.write(json.dumps(r) + "\n")

    sizes = Counter(min(r["size"], 20) for r in fam_rows)
    multi = sum(1 for r in fam_rows if len(r["collections"]) > 1)
    print(f"no matn of their own: {sum(no_matn.values()):,} ({dict(no_matn)})")
    print(f"parallel links: {len(kept):,} kept of {len(parallels):,} ({curated} curated in-collection links added)")
    print(f"cross-references attached to the record they point to: {len(refers_to):,}")
    print(f"families: {len(fam_rows):,}; spanning 2+ collections: {multi:,}; reports in a family: {len(fam_of):,}")
    print(f"family sizes: {dict(sorted(sizes.items()))}; largest: {max((r['size'] for r in fam_rows), default=0)}")
    f1 = fam_of.get("SB-HD0001")
    if f1:
        row = next(r for r in fam_rows if r["id"] == f1)
        print(f"Bukhari 1 family {f1}: {row['size']} versions in {row['collections']}: {row['members']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
