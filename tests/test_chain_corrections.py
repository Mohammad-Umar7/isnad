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


@pytest.mark.parametrize("hid", sorted(FIXES))
def test_corrected_report_holds_exactly_its_hand_read_routes(store, hid):
    got = stored_routes(store, hid)
    assert sorted(tuple(p) for p, _ in got) == sorted(tuple(r["path"]) for r in FIXES[hid]["routes"])
    assert all(h["via"] == "corrected" for _, hops in got for h in hops)
    muallaq = {tuple(r["path"]) for r in FIXES[hid]["routes"] if r.get("muallaq")}
    for path, hops in got:
        assert (hops[-1]["kind"] == "muallaq") == (tuple(path) in muallaq)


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
        for r in fix["routes"]:
            assert set(r["path"]) <= tags[hid], hid
            assert len(set(r["path"])) == len(r["path"]), hid
