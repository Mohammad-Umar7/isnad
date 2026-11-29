"""Route identity: every route id of every report is one complete recorded
route, walkable from its own ROOT to the compiler by exactly one path, and
never a splice of two branches."""

from isnad.store import query_text

CHECK = """
UNWIND $ids AS hid
MATCH (h:Hadith {id: hid})-[rt:ROOT]->(root)
WITH h, rt.route AS k, root
OPTIONAL MATCH p = (root) (()-[r:TRANSMITTED WHERE r.hadith = h.id AND r.route = k]->())+ (:Compiler)
WITH h, k, count(p) AS paths WHERE paths <> 1
RETURN h.id AS id, k, paths
"""


def test_every_multi_route_report_has_exactly_one_path_per_route(store):
    ids = [r["id"] for r in store.run("MATCH (h:Hadith) WHERE h.routes > 1 RETURN h.id AS id")]
    assert len(ids) > 3000
    bad = []
    for i in range(0, len(ids), 2000):
        bad += store.run(CHECK, ids=ids[i:i + 2000])
    assert bad == []


def test_route_count_matches_root_edges(store):
    row = store.one("MATCH (h:Hadith) WITH sum(h.routes) AS routes "
                    "MATCH ()-[r:ROOT]->() RETURN routes, count(r) AS roots")
    assert row["routes"] == row["roots"]


def test_tahwil_routes_are_distinct(store):
    routes = store.run(query_text("trace_routes"), id="SN-HD0075")
    assert [r["route"] for r in routes] == [0, 1, 2]
    fifth = {r["names"][4] for r in routes}
    assert len(fifth) == 3  # Ibn al-Mubarak, Malik, Hammad: three different students of Yahya


def test_report_with_two_companions_has_two_roots(store):
    # Sunan an-Nasa'i 2440: "Suhayb heard it from Abu Hurayra and from Abu Sa'id"
    roots = store.run("MATCH (:Hadith {id: 'SN-HD2440'})-[rt:ROOT]->(n) RETURN DISTINCT n.id AS id")
    assert {r["id"] for r in roots} == {"HN04396", "HN03260"}


def test_a_closing_note_is_not_a_root(store):
    # Sahih al-Bukhari 3207: the Mi'raj report is Anas from Malik ibn Sa'sa'a; the
    # closing "wa qala Hammam an Qatada an al-Hasan an Abi Hurayra" is a note
    roots = store.run("MATCH (:Hadith {id: 'SB-HD3207'})-[rt:ROOT]->(n) RETURN DISTINCT n.id AS id")
    assert {r["id"] for r in roots} == {"HN06677"}
