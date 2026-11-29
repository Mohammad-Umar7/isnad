"""Report families mean "versions of the same report", not a topic.

These run on data/derived/{families,matn,parallels}.jsonl, the output of
pipeline/families.py, so a change to the clustering that brings back the old
merges fails here before it reaches the store."""

import json
from pathlib import Path

import pytest

from isnad.matn import starts_with_isnad

DERIVED = Path(__file__).resolve().parents[1] / "data" / "derived"
ORDER = {"SB": 1, "SM": 2, "SD": 3, "JT": 4, "SN": 5, "IM": 6}


def _load(name):
    path = DERIVED / name
    if not path.exists():
        pytest.skip(f"data/derived/{name} not built")
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


@pytest.fixture(scope="module")
def families():
    return {f["id"]: f for f in _load("families.jsonl")}


@pytest.fixture(scope="module")
def matn():
    return {r["id"]: r for r in _load("matn.jsonl")}


def family_of(matn, hid):
    return matn[hid]["family"]


def test_bukhari_1_family(families, matn):
    f = families["F-SB-HD0001"]
    # the 14 versions of Umar's «إنما الأعمال بالنيات» ...
    old = ["SB-HD0001", "SB-HD0054", "SB-HD2529", "SB-HD3898", "SB-HD5070", "SB-HD6689", "SB-HD6953",
           "SM-HD4927", "SD-HD2201", "JT-HD1647", "SN-HD0075", "SN-HD3467", "SN-HD3825", "IM-HD4227"]
    # ... and Muslim's second record, «بإسناد مالك ومعنى حديثه», which points back to Muslim 4927
    assert f["members"] == old[:8] + ["SM-HD4928"] + old[8:]
    assert f["collections"] == ["IM", "JT", "SB", "SD", "SM", "SN"]
    assert f["attached"] == ["SM-HD4928"]
    assert matn["SM-HD4928"]["refers_to"] == "SM-HD4927"


def test_eclipse_family_no_longer_holds_unrelated_reports(families, matn):
    # old F-SB-HD0029: 60 eclipse reports from 13 Companions glued to unrelated ones
    eclipse = ["SB-HD0029", "SB-HD1041", "SB-HD1044", "SB-HD1052", "SM-HD2091", "SM-HD2109", "SM-HD2115",
               "SD-HD1180", "SN-HD1463", "SN-HD1494", "IM-HD1261"]
    unrelated = ["SB-HD4621", "SB-HD6485", "SB-HD6486", "SB-HD6637", "JT-HD2313", "IM-HD4191",   # «لو تعلمون ما أعلم»
                 "JT-HD2312", "IM-HD4190",                                                   # «أطت السماء»
                 "SM-HD6677"]                                                                # the woman and the cat
    eclipse_fams = {family_of(matn, h) for h in eclipse} - {None}
    for h in unrelated:
        assert family_of(matn, h) not in eclipse_fams, h
    # Ibn Abbas's report and Abu Mas'ud's are different reports
    assert family_of(matn, "SB-HD0029") != family_of(matn, "SB-HD1041")
    assert families[family_of(matn, "SB-HD0029")]["size"] < 20


def test_sermon_formula_no_longer_glues_reports(matn):
    # old F-SB-HD0086, held together by «فحمد الله وأثنى عليه بما هو أهله ثم قال أما بعد»
    reports = {
        "Hawazin delegation": "SB-HD2307",
        "the Makhzumi thief": "SB-HD3475",
        "Ibn al-Utbiyya": "SB-HD1500",
        "ghulul": "SB-HD3073",
        "the Ifk sermon": "SB-HD4757",
        "Asma's eclipse sermon": "SB-HD0184",
        "Umar's Saqifa speech": "SB-HD6830",
    }
    fams = [family_of(matn, h) for h in reports.values()]
    present = [f for f in fams if f]
    assert len(present) == len(set(present)), dict(zip(reports, fams))


def test_isnad_only_family_is_gone(families, matn):
    # old F-SM-HD0133: 47 of 51 "matns" were isnad text («... عن الزهري بهذا الإسناد»)
    old = ("SM-HD0133 SM-HD0188 SM-HD0275 SM-HD0808 SM-HD0877 SM-HD1034 SM-HD1036 SM-HD1127 SM-HD1375 "
           "SM-HD1713 SM-HD1898 SM-HD1901 SM-HD2184 SM-HD2206 SM-HD2321 SM-HD2372 SM-HD2434 SM-HD3807 "
           "SM-HD4131 SM-HD4179 SM-HD4210 SM-HD4236 SM-HD4392 SM-HD4399 SM-HD4419 SM-HD4436 SM-HD4608 "
           "SM-HD5006 SM-HD5505 SM-HD5516 SM-HD5527 SM-HD5579 SM-HD5650 SM-HD5672 SM-HD5767 SM-HD5806 "
           "SM-HD5814 SM-HD5899 SM-HD6154 SM-HD6184 SM-HD6193 SM-HD6201 SM-HD6480 SM-HD6634 SM-HD7236 "
           "SM-HD7238 SM-HD7246 SM-HD7376 SM-HD7426 SM-HD7529 SD-HD5030").split()
    counts = {}
    for h in old:
        f = family_of(matn, h)
        if f:
            counts[f] = counts.get(f, 0) + 1
    assert max(counts.values()) <= 2, counts
    # Muslim 133 is a cross-reference to Muslim 132 (the death of Abu Talib) and sits with it
    assert matn["SM-HD0133"]["refers_to"] == "SM-HD0132"
    assert family_of(matn, "SM-HD0133") == family_of(matn, "SM-HD0132")


def test_no_member_matn_starts_with_an_isnad_verb(families, matn):
    bad = [m for f in families.values() for m in f["members"]
           if matn[m]["matn_ar"] and starts_with_isnad(matn[m]["matn_ar"])]
    assert bad == []


def test_records_without_matn_join_only_through_their_referent(families, matn):
    for f in families.values():
        members = set(f["members"])
        assert any(matn[m]["matn_ar"] for m in members), f["id"]
        for m in members:
            if not matn[m]["matn_ar"]:
                assert matn[m]["no_matn"] == "cross_reference", m
                assert matn[m]["refers_to"] in members, m


def test_no_giant_families(families):
    assert max(f["size"] for f in families.values()) <= 40


def test_family_ids_and_order(families, matn):
    def canonical(hid):
        coll, num = hid.split("-HD")
        return ORDER[coll], int(num)

    for fid, f in families.items():
        assert f["members"] == sorted(f["members"], key=canonical)
        assert fid == "F-" + f["members"][0]
        assert f["size"] == len(f["members"]) >= 2
        assert all(matn[m]["family"] == fid for m in f["members"])


def test_parallel_links_stay_inside_a_family(matn):
    for p in _load("parallels.jsonl"):
        assert matn[p["a"]]["family"] and matn[p["a"]]["family"] == matn[p["b"]]["family"]
