"""Chains corrected by hand (data/references/chain_corrections.json) are the
routes the store holds for those reports, exactly: every route the text
states, nothing the text does not, and the wrong hops gone."""

import json
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXES = {k: v for k, v in json.loads((ROOT / "data" / "references" / "chain_corrections.json")
                                     .read_text(encoding="utf-8")).items() if not k.startswith("_")}


def stored_routes(store, hid):
    rows = store.run("MATCH (t:Narrator)-[r:TRANSMITTED]->(s) WHERE r.hadith = $id "
                     "RETURN r.route AS route, r.pos AS pos, t.id AS t, s.id AS s, r.via AS via, r.kind AS kind",
                     id=hid)
    routes = defaultdict(list)
    for r in rows:
        routes[r["route"]].append(r)
    out = []
    for hops in routes.values():
        hops.sort(key=lambda x: x["pos"])
        out.append(([h["t"] for h in hops], hops))
    return out


ROUTED = sorted(k for k, v in FIXES.items() if v.get("routes"))
RETAGGED = sorted(k for k, v in FIXES.items() if v.get("retag"))


@pytest.mark.parametrize("hid", ROUTED)
def test_corrected_report_holds_exactly_its_hand_read_routes(store, hid):
    got = stored_routes(store, hid)
    fix = FIXES[hid]
    want = [tuple(r["path"]) for r in fix["routes"]]
    muallaq = {tuple(r["path"]) for r in fix["routes"] if r.get("muallaq")}
    if not fix.get("inherit"):
        assert sorted(tuple(p) for p, _ in got) == sorted(want)
        assert all(h["via"] == "corrected" for _, hops in got for h in hops)
    for path, hops in got:
        # an inheriting entry may carry the upper chain of the record it
        # points back to, above the hand-read part, marked inherited
        tail = max((w for w in want if tuple(path[-len(w):]) == w), key=len, default=None)
        assert tail is not None, (hid, path)
        upper = hops[:len(path) - len(tail)]
        assert all(h["via"] == "inherited" for h in upper)
        assert all(h["via"] == "corrected" for h in hops[len(upper):])
        assert (hops[-1]["kind"] == "muallaq") == (tail in muallaq)


@pytest.mark.parametrize("hid,teacher,student", [
    ("SB-HD1444", "HN02148", "HN04002"),  # Tawus never heard Ja'far ibn Rabi'a here
    ("SB-HD3094", "HN06900", "HN06660"),  # Malik ibn Aws did not hear Muhammad ibn Jubayr
    ("SB-HD6404", "HN04099", "HN06207"),  # al-Sha'bi did not teach Amr ibn Maymun
    ("SD-HD0027", "HN07633", "HN00488"),  # Ahmad did not hear Ma'mar directly
    ("SD-HD2070", "HN00746", "HN05594"),  # Ayyub did not teach Urwa
    ("SD-HD3142", "HN07016", "HN06659"),  # Malik from Ayyub, not from Ibn Sirin («المعنى، عن أيوب»)
    ("SD-HD2744", "HN04967", "HN06659"),  # Malik from Nafi', not from Ibn Umar
    ("SD-HD4202", "HN03443", "HN08271"),  # Yahya al-Qattan did not hear Sufyan here
    ("SD-HD4731", "HN03795", "HN02492"),  # Hammad did not hear Shu'ba here
])
def test_the_wrong_hop_is_gone(store, hid, teacher, student):
    assert not store.run("MATCH (:Narrator {id: $t})-[r:TRANSMITTED]->(:Narrator {id: $s}) WHERE r.hadith = $id "
                         "RETURN r.route AS route", t=teacher, s=student, id=hid)


def test_corrections_use_only_tagged_narrators():
    chains = ROOT / "data" / "derived" / "chains.jsonl"
    if not chains.exists():
        pytest.skip("data/derived not present")
    tags = defaultdict(set)
    for line in chains.open(encoding="utf-8"):
        r = json.loads(line)
        if r["hadith"] in FIXES:
            tags[r["hadith"]].add(r["narrator"])
    for hid, fix in FIXES.items():
        if not fix.get("routes"):
            continue
        # a narrator the source left untagged is allowed only with the words
        # of the text that name him (fix["added"])
        named = tags[hid] | {a["narrator"] for a in fix.get("added", []) if a.get("text") and a.get("why")}
        for r in fix["routes"]:
            assert set(r["path"]) <= named, hid
            assert len(set(r["path"])) == len(r["path"]), hid


@pytest.mark.parametrize("hid", RETAGGED)
def test_a_retagged_report_names_the_right_person(store, hid):
    on = {r["n"] for r in store.run("MATCH (n:Narrator)-[r:TRANSMITTED]->() WHERE r.hadith = $id RETURN n.id AS n "
                                    "UNION MATCH ()-[r:TRANSMITTED]->(n:Narrator) WHERE r.hadith = $id RETURN n.id AS n",
                                    id=hid)}
    for wrong, right in FIXES[hid]["retag"].items():
        assert right in on and wrong not in on, (hid, wrong, right)


DATES = {k: v for k, v in json.loads((ROOT / "data" / "references" / "date_corrections.json")
                                     .read_text(encoding="utf-8")).items() if not k.startswith("_")}


@pytest.mark.parametrize("nid", sorted(DATES))
def test_corrected_dates_are_in_the_store_and_clear_the_false_flag(store, nid):
    n = store.one("MATCH (n:Narrator {id: $id}) RETURN n.death_min AS dmin, n.death_max AS dmax, "
                  "n.birth_min AS bmin, n.death_year_source AS src", id=nid)
    fix = DATES[nid]
    if "death_min" in fix:
        assert (n["dmin"], n["dmax"]) == (fix["death_min"], fix["death_max"])
    if "birth_min" in fix:
        assert n["bmin"] == fix["birth_min"]
    assert n["src"].startswith("corrected by hand")
    flags = store.run("MATCH (t:Narrator)-[a:TAUGHT]->(s:Narrator) WHERE (t.id = $id OR s.id = $id) "
                      "AND a.chronology IN ['impossible', 'implausible'] RETURN t.name_en AS t, s.name_en AS s", id=nid)
    assert not flags, flags
