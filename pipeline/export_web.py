"""Step 7: export the graph from the Relate store for the in-browser explorer.

The explorer runs Relate's WebAssembly build in the page and loads these
files into an in-memory Relate database, then asks it the *same* Cypher the
CLI and MCP server use. Everything is read back out of data/isnad/ with
Cypher, so the browser sees exactly what the store holds.

Files are columnar JSON ({"cols": [...], "rows": [[...], ...]}) to stay small:

  meta.json        counts, collections, critics, rank labels
  narrators.json   6,786 narrators with dates, grades, city, dependence
  links.json       30K aggregated teacher -> student links with evidence
  cities.json      recorded places with coordinates
  reports.json     34K reports: label, family, routes, a named scholar's
                   grade where sunnah.com prints one (no text)
  families.json    report families with their collections
  hops.json        every transmission hop as integers (loaded per family)
  text_en.json     English text where the store has it
  text_ar.json     folded Arabic matn (no diacritics) for search and display
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import relate  # noqa: E402

sys.path.insert(0, str(ROOT / "pipeline"))
from grades import RANK_LABELS  # noqa: E402

STORE = Path(os.environ.get("ISNAD_STORE", ROOT / "data" / "isnad"))
OUT = ROOT / "web" / "data"

EVIDENCE = ["recorded", "recurrent", "attested"]
CHRONO = ["ok", "unknown", "tight", "implausible", "impossible"]
COMPILERS = ["SB", "SM", "SD", "JT", "SN", "IM"]


def rows(db, q, **p):
    return [dict(r) for r in db.execute(q, p)]


def write(name: str, obj) -> int:
    path = OUT / name
    data = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    path.write_text(data, encoding="utf-8")
    return len(data.encode("utf-8"))


def columnar(records: list[dict], cols: list[str]) -> dict:
    return {"cols": cols, "rows": [[r.get(c) for c in cols] for r in records]}


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    db = relate.connect(str(STORE), read_only=True)

    stats = rows(db, (Path(ROOT / "queries" / "stats.cypher").read_text(encoding="utf-8").rstrip().rstrip(";")))[0]
    collections = rows(db, "MATCH (c:Collection) RETURN c.code AS code, c.name AS name, c.name_ar AS name_ar, "
                           "c.compiler AS compiler, c.died_ah AS died ORDER BY c.ord")

    # narrators, with the primary recorded city and corpus-wide dependence
    nar = rows(db, "MATCH (n:Narrator) WITH n, n.city AS city "
                   "OPTIONAL MATCH (n)<-[t:THROUGH]-(:Hadith) "
                   "RETURN n.id AS id, n.name_en AS name, n.popular_name AS name_ar, n.generation AS gen, "
                   "n.death_year AS died, n.birth_year AS born, n.rank_ibn_hajar AS rank, "
                   "n.grade_ibn_hajar AS grade_ar, n.rank_dhahabi AS rank_d, n.grade_dhahabi AS grade_d_ar, "
                   "n.link_confidence AS link, n.versions AS versions, city, "
                   "count(t) AS touched, sum(CASE WHEN t.on_all_routes THEN 1 ELSE 0 END) AS sole, n.num AS num, "
                   "n.tabaqa AS tabaqa, n.death_year_source AS died_src, n.death_min AS died_min, "
                   "n.death_max AS died_max, n.mixed_ibn_hajar AS mixed, n.disputed_ibn_hajar AS disputed, "
                   "n.name_en_exact AS exact, n.name_en_disambig AS dname, n.label_ibn_hajar AS rank_label "
                   "ORDER BY num")
    # each narrator's most widely transmitted report (largest family they sit
    # on a route of), so the galaxy can open a chain tower for them
    tops = rows(db, "MATCH (n:Narrator)<-[:THROUGH]-(h:Hadith)-[:VERSION_OF]->(f:Family) "
                    "WITH n, h, f ORDER BY f.size DESC, h.id "
                    "RETURN n.id AS id, collect(h.id)[0] AS top")
    top_of = {t["id"]: t["top"] for t in tops}
    for n in nar:
        n["top"] = top_of.get(n["id"])
    index = {n["id"]: i for i, n in enumerate(nar)}
    size = write("narrators.json", columnar(nar, ["id", "name", "name_ar", "gen", "died", "born", "rank",
                                                  "grade_ar", "rank_d", "grade_d_ar", "link", "versions",
                                                  "city", "touched", "sole", "top", "tabaqa", "died_src", "died_min",
                                                  "died_max", "mixed", "disputed", "exact", "dname",
                                                  "rank_label"]))
    print(f"  narrators.json  {len(nar):>7,}  {size / 1e6:5.2f} MB")

    links = rows(db, "MATCH (t:Narrator)-[a:TAUGHT]->(s:Narrator) RETURN t.id AS t, s.id AS s, a.versions AS v, "
                     "a.evidence AS e, a.chronology AS c, a.n_collections AS nc, a.gap_years AS gap, "
                     "a.reconstructed_only AS ro")
    link_rows = [[index[l["t"]], index[l["s"]], l["v"], EVIDENCE.index(l["e"]), CHRONO.index(l["c"]), l["nc"],
                  l["gap"], 1 if l["ro"] else 0] for l in links]
    size = write("links.json", {"cols": ["t", "s", "versions", "evidence", "chronology", "collections", "gap", "recon_only"],
                                "evidence": EVIDENCE, "chronology": CHRONO, "rows": link_rows})
    print(f"  links.json      {len(links):>7,}  {size / 1e6:5.2f} MB")

    cities = rows(db, "MATCH (c:City) OPTIONAL MATCH (c)<-[:LIVED_IN]-(n) RETURN c.key AS key, c.name AS name, "
                      "c.lat AS lat, c.lon AS lon, c.kind AS kind, count(n) AS narrators ORDER BY narrators DESC")
    size = write("cities.json", columnar(cities, ["key", "name", "lat", "lon", "kind", "narrators"]))
    print(f"  cities.json     {len(cities):>7,}  {size / 1e6:5.2f} MB")

    fams = rows(db, "MATCH (f:Family) RETURN f.id AS id, f.size AS size, f.collections AS collections "
                    "ORDER BY f.size DESC, f.id")
    fidx = {f["id"]: i for i, f in enumerate(fams)}
    size = write("families.json", columnar(fams, ["id", "size", "collections"]))
    print(f"  families.json   {len(fams):>7,}  {size / 1e6:5.2f} MB")

    reps = rows(db, "MATCH (h:Hadith) OPTIONAL MATCH (h)-[rt:ROOT]->(n:Narrator) "
                    "WITH h, rt.route AS k, n ORDER BY k "
                    "WITH h, [x IN collect(n.id) WHERE x IS NOT NULL] AS roots "
                    "RETURN h.id AS id, h.collection AS c, h.number AS n, h.family AS f, "
                    "h.routes AS r, h.reconstructed AS x, h.chapter_en AS ch, h.text_en AS en, "
                    "h.matn_fold AS ar, h.type AS type, roots, h.seq AS seq, h.label AS label, "
                    "h.cite_url AS cite_url, h.url AS source, h.shamela AS shamela, h.refers_to AS refers, "
                    "h.compiler_note AS note "
                    "ORDER BY c, seq")
    ridx = {r["id"]: i for i, r in enumerate(reps)}
    # a named scholar's grade (the four Sunan): each distinct (grader, words,
    # class) once in a table, each report a list of indices into it
    graded = rows(db, "MATCH (h:Hadith)-[g:GRADED]->(c:Critic) RETURN h.id AS h, c.id AS by, g.grade AS grade, "
                      "g.class AS cls, g.detail AS detail ORDER BY h, by")
    gtable: list[list] = []
    gkey: dict[tuple, int] = {}
    gof: dict[str, list[int]] = {}
    for g in graded:
        k = (g["by"], g["grade"], g["cls"])
        if k not in gkey:
            gkey[k] = len(gtable)
            gtable.append(list(k))
        gof.setdefault(g["h"], []).append(gkey[k])
    # a grader's own reasons (Zubair Ali Za'i's), loaded when a report opens
    notes = {}
    for g in graded:
        if g.get("detail"):
            notes.setdefault(ridx[g["h"]], {})[g["by"]] = g["detail"]
    size = write("grade_notes.json", notes)
    print(f"  grade_notes.json {len(notes):>6,}  {size / 1e6:5.2f} MB")
    rep_rows = [[r["id"], r["c"], r["n"], fidx.get(r["f"], -1), r["r"], 1 if r["x"] else 0, r["ch"], r["type"],
                 [index[x] for x in r["roots"]], r["label"], r["shamela"], r["refers"], gof.get(r["id"]), r["note"]]
                for r in reps]
    # links are rebuilt in the browser from the label and number (data.js):
    # shipping 34K URLs would double the file
    size = write("reports.json", {"cols": ["id", "collection", "number", "family", "routes", "reconstructed",
                                           "chapter", "type", "roots", "label", "shamela", "refers", "grades", "note"],
                                  "grades": {"cols": ["by", "grade", "class"], "rows": gtable},
                                  "rows": rep_rows})
    print(f"  reports.json    {len(reps):>7,}  {size / 1e6:5.2f} MB")
    en = {i: r["en"] for i, r in enumerate(reps) if r["en"]}
    size = write("text_en.json", en)
    print(f"  text_en.json    {len(en):>7,}  {size / 1e6:5.2f} MB")
    ar = [r["ar"] or "" for r in reps]
    size = write("text_ar.json", ar)
    print(f"  text_ar.json    {len(ar):>7,}  {size / 1e6:5.2f} MB")

    # five ints per hop: report, route, teacher, student (<0 = compiler),
    # flags (1 reconstructed, 2 muallaq, 4 inherited, 8 partial), in route order
    hops = rows(db, "MATCH (t:Narrator)-[r:TRANSMITTED]->(s) RETURN r.hadith AS h, r.route AS route, r.pos AS pos, "
                    "t.id AS t, s.id AS s, r.reconstructed AS rc, r.kind AS kind, r.inherited AS inh, "
                    "r.partial AS part ORDER BY h, route, pos")
    flat = []
    for h in hops:
        s = h["s"]
        sidx = -(COMPILERS.index(s.split(":")[1]) + 1) if s.startswith("COMPILER:") else index[s]
        flags = (1 if h["rc"] else 0) | (2 if h["kind"] == "muallaq" else 0) | (4 if h["inh"] else 0) | (8 if h["part"] else 0)
        flat.extend([ridx[h["h"]], h["route"], index[h["t"]], sidx, flags])
    size = write("hops.json", flat)
    print(f"  hops.json       {len(hops):>7,}  {size / 1e6:5.2f} MB")

    critics = rows(db, "MATCH (c:Critic) RETURN c.id AS id, c.name AS name, c.work AS work, c.grades AS grades, "
                       "c.died_ah AS died ORDER BY c.grades, c.died_ah")
    meta = {
        "stats": stats, "collections": collections, "compilers": COMPILERS,
        "ranks": {str(k): {"en": v[0], "ar": v[1]} for k, v in RANK_LABELS.items()},
        "critics": critics,
        "generated": time.strftime("%Y-%m-%d"),
    }
    write("meta.json", meta)
    db.close()
    print(f"web export done in {time.time() - t0:.1f}s -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
