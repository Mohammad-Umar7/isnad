"""Corpus-wide checks that every route is a chain the Arabic text states, and
the worked reports the documentation cites.

The routes come from data/derived/hops.jsonl when the pipeline has been run
here, otherwise from the committed Relate store (TRANSMITTED edges), so the
same checks run locally and in CI. The check that every text hop joins two
adjacent names of the isnad re-reads the Arabic and needs data/derived; it is
skipped without it.
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
# ISNAD_TEST_FROM_STORE=1 runs the store path locally, as CI does
HAVE_DERIVED = ((DERIVED / "hops.jsonl").exists() and (DERIVED / "chains.jsonl").exists()
                and not os.environ.get("ISNAD_TEST_FROM_STORE"))
COMPILER_BORN = {"SB": 194, "SM": 204, "SD": 202, "JT": 209, "SN": 215, "IM": 209}  # AH

# Reports whose compiler's teacher fails the dates or generations because
# the source records are wrong, not the reading of the isnad. Each must be a
# genuine source defect; a new entry needs a one-line reason.
KNOWN_IMPLAUSIBLE_TEACHER = {
    "IM-HD3360",  # Abd al-Rahman ibn Abd Allah al-Jazari, Ibn Majah's teacher (he hears Affan), coded generation 8
    "SD-HD2218",  # Muhammad ibn al-Wazir al-Misri, Abu Dawud's teacher ("qara'tu ala"), coded generation 8
    "JT-HD2316",  # Sulayman ibn Abd al-Jabbar, al-Tirmidhi's teacher (tabaqa 11): dictionary death 151-160 is a date error
    "JT-HD3870",  # the same Sulayman ibn Abd al-Jabbar date error
}


def _jsonl(name):
    with (DERIVED / name).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


@pytest.fixture(scope="module")
def corpus(request):
    """{hadith: {route: [hop, ...] in order}} and {narrator: (generation, died)}."""
    if HAVE_DERIVED:
        rows = _jsonl("hops.jsonl")
        import routes as RT

        sh = {n["id"]: n for n in _jsonl("narrators_sh.jsonl")}
        # the same dates as the store: the latest death any recorded opinion allows
        died = RT.latest_deaths(sh, _jsonl("narrator_links.jsonl"), _jsonl("narrators_ar.jsonl"))
        nar = {i: (n.get("generation"), died.get(i)) for i, n in sh.items()}
    else:
        store = request.getfixturevalue("store")
        rows = store.run(
            "MATCH (t)-[r:TRANSMITTED]->(s) RETURN r.hadith AS hadith, r.route AS route, r.pos AS pos, "
            "t.id AS teacher, s.id AS student, r.reconstructed AS reconstructed, r.kind AS kind, "
            "r.inherited AS inherited, r.partial AS partial, r.via AS via")
        nar = {r["id"]: (r["g"], r["d"]) for r in
               # the latest death any recorded opinion allows (the store's death_year
               # is the dictionary's chosen opinion, not SemanticHadith's year), and
               # the generation numbers the parser used (the store shows Ibn Hajar's)
               store.run("MATCH (n:Narrator) RETURN n.id AS id, coalesce(n.generation_sh, n.generation) AS g, "
                         "coalesce(n.death_max, n.death_year) AS d")}
    routes: dict[str, dict[int, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        r.setdefault("kind", None)
        r["kind"] = r["kind"] or "heard"
        r["inherited"] = bool(r.get("inherited"))
        r["partial"] = bool(r.get("partial"))
        r["via"] = r.get("via") or ("attested" if r.get("reconstructed") else "text")
        routes[r["hadith"]][r["route"]].append(r)
    for hid in routes:
        for k in routes[hid]:
            routes[hid][k].sort(key=lambda x: x["pos"])
    return routes, nar


def paths(corpus, hid):
    routes, _ = corpus
    return [[hs[0]["teacher"]] + [h["student"] for h in hs] for _, hs in sorted(routes[hid].items())]


def gen(corpus, x):
    return corpus[1].get(x, (None, None))[0]


# ------------------------------------------------------------------ corpus checks

def test_every_route_is_a_simple_path_to_its_compiler(corpus):
    routes, _ = corpus
    assert len(routes) > 33000
    bad = []
    for hid, rs in routes.items():
        for k, hs in rs.items():
            p = [hs[0]["teacher"]] + [h["student"] for h in hs]
            ok = [h["pos"] for h in hs] == list(range(len(hs))) and \
                all(a["student"] == b["teacher"] for a, b in zip(hs, hs[1:])) and \
                p[-1] == "COMPILER:" + hid[:2] and len(set(p)) == len(p) and \
                not any(x.startswith("COMPILER") for x in p[:-1])
            if not ok:
                bad.append((hid, k))
    assert bad == []


# Hops the text itself states although the "Companion" below is counted one
# only for a childhood sighting (Ibn Hajar's first generation).
TEXT_STATES_IT = {
    # «عن سباع بن ثابت، أن محمد بن ثابت بن سباع أخبره، أن أم كرز أخبرته»
    ("JT-HD1516", "HN06892", "HN03204"),
}


def test_no_later_narrator_is_placed_above_a_companion(corpus):
    routes, _ = corpus
    bad = [(hid, h["teacher"], h["student"]) for hid, rs in routes.items() for hs in rs.values() for h in hs
           if not h["student"].startswith("COMPILER") and gen(corpus, h["student"]) == 1
           and (gen(corpus, h["teacher"]) or 0) >= 3]
    assert [b for b in bad if b not in TEXT_STATES_IT] == []


def test_inferred_hops_respect_generation_order(corpus):
    """Hops the pipeline infers (a convergence, the dictionaries, generations)
    never make a narrator two or more generations younger the teacher."""
    routes, _ = corpus
    bad = set()
    for hid, rs in routes.items():
        for hs in rs.values():
            for h in hs:
                if h["via"] in ("convergence", "attested", "generation", "elliptical") and not h["student"].startswith("COMPILER"):
                    gt, gs = gen(corpus, h["teacher"]), gen(corpus, h["student"])
                    if gt and gs and gt - gs >= 2:
                        bad.add((hid, h["teacher"], h["student"]))
    assert bad == set(), sorted(bad)[:20]


def test_text_hops_rarely_invert_generations(corpus):
    """A hop the text states can still look inverted: the generation codes are
    Ibn Hajar-style tabaqat and a narrator of tabaqa 4 does narrate from one of
    tabaqa 6. Big inversions would mean a misread isnad."""
    routes, _ = corpus
    big = {(hid, h["teacher"], h["student"]) for hid, rs in routes.items() for hs in rs.values() for h in hs
           if not h["student"].startswith("COMPILER") and gen(corpus, h["teacher"]) and gen(corpus, h["student"])
           and gen(corpus, h["teacher"]) - gen(corpus, h["student"]) >= 4}
    assert len(big) <= 15, sorted(big)


def test_compiler_hops_are_plausible_hearings(corpus):
    """The last narrator of a route the compiler heard ('kind' heard) is of his
    teachers' rank and alive after the compiler was born; anything else is
    marked muallaq (Bukhari's ta'liq, or a record that starts mid-isnad)."""
    routes, nar = corpus
    bad = set()
    for hid, rs in routes.items():
        for hs in rs.values():
            last = hs[-1]
            if last["kind"] != "heard":
                continue
            g, d = nar.get(last["teacher"], (None, None))
            if (g is not None and g <= 8) or (d is not None and d < COMPILER_BORN[hid[:2]]):
                bad.add(hid)
    assert bad <= KNOWN_IMPLAUSIBLE_TEACHER, sorted(bad - KNOWN_IMPLAUSIBLE_TEACHER)


def test_co_narrators_are_not_chained():
    """Two compiler's teachers named together ("X and Y told us") are never
    teacher and student of each other."""
    if not HAVE_DERIVED:
        pytest.skip("needs data/derived")
    import re
    from isnad.arabic import fold
    pat = re.compile(r"^(?:و?حدثنا|و?حدثني|و?اخبرنا|و?حدثناه) (\S+(?: بن \S+)?) و(\S+)")
    hops = defaultdict(list)
    for r in _jsonl("hops.jsonl"):
        hops[r["hadith"]].append(r)
    # every report whose text opens "haddathana X wa Y qala": the hop between
    # its first two compiler's teachers must not exist
    chains = defaultdict(list)
    for r in _jsonl("chains.jsonl"):
        chains[r["hadith"]].append((r["pos"], r["narrator"]))
    texts = {h["id"]: h["text_ar"] for h in _jsonl("hadith.jsonl")}
    bad = []
    for hid, rows in chains.items():
        f = fold(texts.get(hid) or "")
        if not pat.match(f) or " قالا " not in f[:200]:
            continue
        seq = [x for _, x in sorted(rows)][::-1]
        if len(seq) < 2:
            continue
        a, b = seq[0], seq[1]
        if any((h["teacher"], h["student"]) in ((a, b), (b, a)) for h in hops[hid]):
            bad.append(hid)
    assert len(bad) <= 10, bad[:20]


@pytest.mark.skipif(not HAVE_DERIVED, reason="re-reads the Arabic; needs data/derived")
def test_every_text_hop_joins_adjacent_names_of_the_isnad():
    """Each hop the text states (via 'text') joins a name to the next name of
    the isnad, allowing for co-narrators listed together (X wa Y ... an Z)."""
    import isnad_parse as P
    import routes as RT

    narrators = {n["id"]: n for n in _jsonl("narrators_sh.jsonl")}
    ctx = RT.build_context(narrators, _jsonl("narrator_links.jsonl"), _jsonl("narrators_ar.jsonl"))
    texts = {h["id"]: h["text_ar"] for h in _jsonl("hadith.jsonl")}
    chains = defaultdict(list)
    for r in _jsonl("chains.jsonl"):
        chains[r["hadith"]].append((r["pos"], r["narrator"]))
    text_hops = defaultdict(set)
    for r in _jsonl("hops.jsonl"):
        if r["via"] == "text" and not r["student"].startswith("COMPILER"):
            text_hops[r["hadith"]].add((r["teacher"], r["student"]))
    total, bad = 0, []
    for hid, hs in text_hops.items():
        res = P.parse_report(hid, texts[hid], [x for _, x in sorted(chains[hid])][::-1], ctx)
        for t, s in hs:
            total += 1
            if not P.grounded(res, t, s, ctx):
                bad.append((hid, t, s))
    assert total > 150000
    # about 290 hops (0.2%) fail this strict reading: co-narrators placed nearer
    # the compiler (al-Nasa'i's "an Hammad, wa al-Harith ..."), "wa akhbarana X"
    # co-teachers and untagged names in between. More than that is a regression.
    assert len(bad) <= 320, bad[:20]


# ------------------------------------------------------------------ worked reports

def test_bukhari_1_family_routes_and_surgery(corpus):
    fam = ["SB-HD0001", "SB-HD0054", "SB-HD2529", "SB-HD3898", "SB-HD5070", "SB-HD6689", "SB-HD6953",
           "SM-HD4927", "SD-HD2201", "JT-HD1647", "SN-HD0075", "SN-HD3467", "SN-HD3825", "IM-HD4227"]
    all_paths = {h: paths(corpus, h) for h in fam}
    assert sum(len(v) for v in all_paths.values()) == 18
    for ps in all_paths.values():
        for p in ps:
            assert p[:4] == ["HN05913", "HN05719", "HN06796", "HN08272"]  # Umar, Alqama, al-Taymi, Yahya
    survive = lambda gone: sum(1 for ps in all_paths.values() if any(gone not in p for p in ps))  # noqa: E731
    assert survive("HN08272") == 0   # without Yahya ibn Sa'id
    assert survive("HN06659") == 10  # without Malik ibn Anas
    # Muslim's next record (SM-HD4928, "kulluhum an Yahya bi-isnad Malik") adds
    # eight routes from Yahya, none through Malik: 0 of 15 and 11 of 15
    all_paths["SM-HD4928"] = paths(corpus, "SM-HD4928")
    assert survive("HN08272") == 0 and survive("HN06659") == 11


def test_muslim_4928_inherits_the_isnad_of_4927(corpus):
    ps = paths(corpus, "SM-HD4928")
    assert len(ps) == 8
    for p in ps:
        assert p[:4] == ["HN05913", "HN05719", "HN06796", "HN08272"]
        assert ("HN05913", "HN08272") not in list(zip(p, p[1:]))  # never Umar -> Yahya
    routes, _ = corpus
    assert all(h["inherited"] for hs in routes["SM-HD4928"].values() for h in hs[:3])


def test_nasai_2440_has_two_companion_roots(corpus):
    ps = paths(corpus, "SN-HD2440")
    assert {p[0] for p in ps} == {"HN04396", "HN03260"}  # Abu Hurayra, Abu Sa'id
    assert all(p[1] == "HN03961" for p in ps)          # both taught Suhayb


def test_bukhari_7_has_one_route_and_no_route_from_its_corroborators(corpus):
    ps = paths(corpus, "SB-HD0007")
    assert ps == [["HN03913", "HN04883", "HN05409", "HN07272", "HN03801", "HN01382", "COMPILER:SB"]]
    if HAVE_DERIVED:
        cor = {(c["narrator"], c["converges_on"]) for c in _jsonl("corroborations.jsonl") if c["hadith"] == "SB-HD0007"}
        assert {("HN03891", "HN07272"), ("HN08621", "HN07272"), ("HN07633", "HN07272")} <= cor


def test_bukhari_3207_is_anas_from_malik_ibn_sasaa(corpus):
    ps = paths(corpus, "SB-HD3207")
    assert all(p[:3] == ["HN06677", "HN00720", "HN06458"] for p in ps)
    assert ["HN06677", "HN00720", "HN06458", "HN08097", "HN08016", "COMPILER:SB"] in ps  # Hudba, Hammam
    flat = {(a, b) for p in ps for a, b in zip(p, p[1:])}
    assert ("HN08035", "HN08418") in flat and ("HN03281", "HN08418") in flat  # Hisham, Sa'id under Yazid
    assert ("HN08035", "HN03281") not in flat and ("HN03281", "HN08035") not in flat
    assert not any(p[0] == "HN04396" for p in ps)  # the Abu Hurayra line is a note, not a route


def test_muslim_783_keeps_al_hasan_and_abu_rafi(corpus):
    ps = paths(corpus, "SM-HD0783")
    assert len(ps) == 8
    flat = {(a, b) for p in ps for a, b in zip(p, p[1:])}
    assert ("HN04396", "HN06458") not in flat          # no Qatada from Abu Hurayra
    assert ("HN01239", "HN06458") in flat and ("HN01239", "HN07525") in flat
    assert not any(p[-2] == "HN07525" for p in ps)     # no Matar -> Muslim


def test_muslim_1645_co_narrators_are_two_routes(corpus):
    ps = paths(corpus, "SM-HD1645")
    assert {p[-2] for p in ps} == {"HN06912", "HN06964"}
    flat = {(a, b) for p in ps for a, b in zip(p, p[1:])}
    assert ("HN06964", "HN06912") not in flat and ("HN06912", "HN06964") not in flat


@pytest.mark.parametrize("hid,expected", [
    ("IM-HD1226", ["HN04049", "HN06058", "HN00133", "HN01765", "HN01003", "HN05049", "COMPILER:IM"]),
    ("SN-HD5189", ["HN04396", "HN01914", "HN05227", "HN06458", "HN02293", "HN00833", "HN02431", "HN00438",
                   "COMPILER:SN"]),
])
def test_linear_isnads_are_not_split(corpus, hid, expected):
    assert paths(corpus, hid) == [expected]


def test_bukhari_5888_keeps_ibn_umar_at_the_root(corpus):
    ps = paths(corpus, "SB-HD5888")
    assert ps and all(p[0] == "HN04967" for p in ps)
    routes, _ = corpus
    kinds = {hs[-1]["kind"] for hs in routes["SB-HD5888"].values()}
    assert kinds == {"heard", "muallaq"}  # "qala ashabuna": the second route is a ta'liq


@pytest.mark.parametrize("hid,n", [("SN-HD0075", 3), ("IM-HD4227", 2), ("SM-HD7292", 2), ("SB-HD5488", 2)])
def test_tahwil_reports_keep_their_routes(corpus, hid, n):
    assert len(paths(corpus, hid)) == n


def test_bukhari_5488_restores_rabia_ibn_yazid(corpus):
    assert all("HN02905" in p for p in paths(corpus, "SB-HD5488"))
