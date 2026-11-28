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
    roots = store.run("MATCH (:Hadith {id: 'SB-HD3207'})-[rt:ROOT]->(n) RETURN DISTINCT n.name_en AS name")
    names = {r["name"] for r in roots}
    assert any(n.startswith("Abu Hurayra") for n in names)
    assert len(names) >= 2
