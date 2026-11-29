"""The analyses ISNAD offers, as plain functions over the store.

Each function returns JSON-ready dicts so the CLI, the MCP server and the web
exporter all say exactly the same thing. The Cypher lives in queries/; this
module resolves human input ("bukhari 1", "Yahya ibn Sa'id") to ids and
shapes the results.
"""

from __future__ import annotations

import re

from .arabic import fold
from .store import Store, shared

_ARABIC = re.compile(r"[؀-ۿ]")

COLLECTION_ALIASES = {
    "SB": ["sb", "bukhari", "al-bukhari", "sahih al-bukhari", "sahih bukhari", "bukhari's sahih"],
    "SM": ["sm", "muslim", "sahih muslim"],
    "SD": ["sd", "abu dawud", "abi dawud", "abudawud", "sunan abi dawud", "sunan abu dawud", "dawud"],
    "JT": ["jt", "tirmidhi", "at-tirmidhi", "al-tirmidhi", "jami at-tirmidhi", "jami al-tirmidhi"],
    "SN": ["sn", "nasai", "nasa'i", "an-nasa'i", "al-nasa'i", "sunan an-nasa'i", "sunan al-nasa'i"],
    "IM": ["im", "ibn majah", "ibnmajah", "sunan ibn majah", "majah"],
}
_ALIAS = {a: code for code, names in COLLECTION_ALIASES.items() for a in names}

NARRATOR_FIELDS = (
    "id: n.id, name: n.name_en, name_ar: n.popular_name, generation: n.generation, died: n.death_year, "
    "born: n.birth_year, rank: n.rank_ibn_hajar, grade: n.label_ibn_hajar, grade_ar: n.grade_ibn_hajar, "
    "dhahabi_rank: n.rank_dhahabi, dhahabi_grade_ar: n.grade_dhahabi, link: n.link_confidence, "
    "versions: n.versions, residence: n.residence, companion: n.companion"
)


def _db(store: Store | None) -> Store:
    return store or shared()


# ---------------------------------------------------------------- resolution

def resolve_report(ref: str, store: Store | None = None) -> dict | None:
    """'SB-HD0001', 'SB:1', 'bukhari 1', 'Sahih Muslim 2905a' -> Hadith props.

    Numbers are read as the citable (sunnah.com) numbering first: 'muslim
    2905a', or 'muslim 2905' for its first part. 'muslim shamela 7292' (or a
    number that exists only in Shamela's numbering) finds the source's own
    numbering, which differs for Sahih Muslim and Sunan an-Nasa'i."""
    db = _db(store)
    ref = ref.strip()
    if re.fullmatch(r"(SB|SM|SD|JT|SN|IM)-HD\d+", ref, re.I):
        return db.one("MATCH (h:Hadith {id: $id}) RETURN h {.*} AS h", id=ref.upper())
    m = re.fullmatch(r"\s*(.+?)[\s:#-]*(\d+)\s*([a-z]?)\s*", ref, re.I)
    if not m:
        return None
    name = m.group(1).strip().lower().rstrip(":#").strip()
    shamela = name.endswith("shamela")
    coll = _ALIAS.get(name.removesuffix("shamela").strip().rstrip(":#").strip())
    if not coll:
        return None
    num, letter = m.group(2), m.group(3).lower()
    if not shamela:
        row = db.one("MATCH (h:Hadith {cite: $c}) RETURN h {.*} AS h ORDER BY h.seq LIMIT 1",
                     c=f"{coll}:{num}{letter}")
        if not row and not letter:
            row = db.one("MATCH (h:Hadith {cite_base: $c}) RETURN h {.*} AS h ORDER BY h.seq LIMIT 1",
                         c=f"{coll}:{num}")
        if row:
            return row
    return db.one("MATCH (h:Hadith {ref: $ref}) RETURN h {.*} AS h", ref=f"{coll}:{num}")


def report(ref: str, store: Store | None = None) -> dict:
    row = resolve_report(ref, store)
    if not row:
        raise LookupError(f"No report {ref!r} in the store. Try 'bukhari 1' or 'SB-HD0001'.")
    return row["h"]


def resolve_narrator(q: str, store: Store | None = None) -> dict:
    """Narrator id ('HN08272') or a name in English or Arabic."""
    db = _db(store)
    q = q.strip()
    if re.fullmatch(r"HN\d+", q, re.I):
        row = db.one(f"MATCH (n:Narrator {{id: $id}}) RETURN n {{{NARRATOR_FIELDS}}} AS n", id=q.upper())
        if row:
            return row["n"]
    terms = fold(q) if _ARABIC.search(q) else _search_terms(q)
    hits = db.query("find_narrator", q=terms, limit=25)
    if not hits:
        raise LookupError(f"No narrator matching {q!r}.")
    best = max(hits, key=lambda h: _name_match(q, h))
    row = db.one(f"MATCH (n:Narrator {{id: $id}}) RETURN n {{{NARRATOR_FIELDS}}} AS n", id=best["id"])
    return row["n"]


def _norm_name(s: str | None) -> list[str]:
    return re.sub(r"[^a-z0-9؀-ۿ ]", " ", (s or "").lower().replace("'", "")).split()


def _name_match(q: str, hit: dict) -> tuple:
    """Rank name hits: exact name, then the query's words as the name's
    opening words in order ("Malik ibn Anas" is not "Anas ibn Malik"), then
    words in order anywhere, then prolific narrators first."""
    if _ARABIC.search(q):
        qt, nt = fold(q).split(), fold(hit.get("name_ar")).split()
    else:
        qt, nt = _norm_name(q), _norm_name(hit.get("name"))
    exact = qt == nt
    prefix = nt[: len(qt)] == qt
    joined = " " + " ".join(nt) + " "
    in_order = (" " + " ".join(qt) + " ") in joined
    return (exact, prefix, in_order, hit.get("versions") or 0, hit.get("score") or 0)


def _search_terms(q: str) -> str:
    # strip apostrophes and punctuation the fulltext parser treats as syntax
    return re.sub(r"[^\w\s]", " ", q).strip()


def narrators_by_id(ids: list[str], store: Store | None = None) -> dict[str, dict]:
    rows = _db(store).run(
        f"MATCH (n:Narrator) WHERE n.id IN $ids RETURN n {{{NARRATOR_FIELDS}}} AS n", ids=list(ids)
    )
    return {r["n"]["id"]: r["n"] for r in rows}


# ------------------------------------------------------------------ analyses

def trace(ref: str, store: Store | None = None) -> dict:
    """Every route of a report, each hop with its evidence and chronology,
    and the weakest graded narrator on each route."""
    db = _db(store)
    h = report(ref, db)
    paths = db.query("trace_routes", id=h["id"])
    hops = db.query("hop_evidence", id=h["id"])
    weakest = {w["route"]: w for w in db.query("weakest_link", id=h["id"])}
    ids = sorted({i for p in paths for i in p["ids"] if not i.startswith("COMPILER:")})
    people = narrators_by_id(ids, db)
    evidence = {(x["teacher"], x["student"]): x for x in hops}

    routes = []
    for i, p in enumerate(paths):
        steps = []
        for a, b in zip(p["ids"], p["ids"][1:]):
            ev = evidence.get((a, b), {})
            steps.append({
                "teacher": a, "student": b,
                "evidence": ev.get("evidence") or ("compiler" if b.startswith("COMPILER:") else None),
                "chronology": ev.get("chronology"), "gap_years": ev.get("gap_years"),
                "hop_versions": ev.get("hop_versions"), "reconstructed": ev.get("reconstructed"),
            })
        w = weakest.get(p["route"])
        routes.append({
            "route": i,
            "narrators": [people.get(x, {"id": x, "name": n}) for x, n in zip(p["ids"], p["names"])],
            "hops": steps,
            "weakest": w and {k: w[k] for k in ("id", "name", "rank", "label", "grade_ar", "ungraded")},
            "flags": [s for s in steps if s["chronology"] in ("impossible", "implausible", "tight")],
        })
    return {"report": _report_card(h, db), "routes": routes}


def _report_card(h: dict, store: Store | None = None) -> dict:
    keep = ("id", "label", "ref", "collection", "number", "shamela", "cite_url", "chapter_en", "text_en", "text_ar",
            "matn_start", "matn_end", "family", "routes", "reconstructed", "type", "elevated", "url", "compiler_note")
    card = {k: h.get(k) for k in keep}
    card["speaker"] = SPEAKER.get(h.get("type") or "none")
    card["grades"] = report_grades(h["id"], store)
    card["grading"] = grading_text(h.get("collection"), card["grades"])
    return card


def report_grades(hadith_id: str, store: Store | None = None) -> list[dict]:
    """A named scholar's grade of the report, as sunnah.com prints it (the
    four Sunan: al-Albani for Abu Dawud, Darussalam's edition for the rest).
    ISNAD grades nothing itself."""
    return _db(store).run(
        "MATCH (:Hadith {id: $id})-[g:GRADED]->(c:Critic) RETURN c.id AS by, c.name AS scholar, "
        "g.grade AS grade, g.detail AS detail, g.class AS class, g.source AS source, g.url AS url ORDER BY by",
        id=hadith_id)


def grading_text(collection: str | None, grades: list[dict]) -> str | None:
    if grades:
        said = "; ".join(f"{g['scholar']}: {g['grade']} ({g['source']})" for g in grades)
        classes = {g["class"] for g in grades}
        differ = bool(classes & {"sahih", "hasan"}) and bool(classes & {"daif", "mawdu"})
        return (f"{said}.{' Scholars differ on this report.' if differ else ''} Each is that scholar's "
                "grading, not ISNAD's: ISNAD does not grade reports.")
    return GRADING.get(collection)


# Whose words a report records, as the source marks it; never inferred.
SPEAKER = {
    "marfu": "Attributed to the Prophet (marfu')",
    "qudsi": "Hadith qudsi: the Prophet relating from Allah",
    "mixed": "Words of the Prophet together with a Companion's (marfu' and mawquf)",
    "mawquf": "Words of a Companion (mawquf), not attributed to the Prophet",
    "maqtu": "Words of a later figure (maqtu'), not attributed to the Prophet",
    "none": "Not marked in the source data",
}
# Being in a collection is not a grading.
# al-Bukhari and Muslim: no grade per report; the ruling islamicurdubooks.com
# prints under every report of the two books, verbatim
_SAHIH = ("Sahih, as a report of {c}: the scholars accepted the book as authentic, and islamicurdubooks.com "
          "prints under every report «{r}». The ruling covers the book's connected reports, not a citation "
          "without a full chain (mu'allaq). Not graded by ISNAD.")
_SUNAN = ("No grade is printed for this report on sunnah.com, and ISNAD does not grade. {c} holds "
          "authentic and weak reports: check a scholar's grading.")
GRADING = {
    "SB": _SAHIH.format(c="Sahih al-Bukhari", r="الحكم على الحديث: أحاديث صحيح البخاريّ كلّها صحيحة"),
    "SM": _SAHIH.format(c="Sahih Muslim", r="الحكم على الحديث: أحاديث صحيح مسلم كلها صحيحة"),
    "SD": _SUNAN.format(c="Sunan Abi Dawud"), "JT": _SUNAN.format(c="Jami at-Tirmidhi"),
    "SN": _SUNAN.format(c="Sunan an-Nasa'i"), "IM": _SUNAN.format(c="Sunan Ibn Majah"),
}


def family_of(ref: str, store: Store | None = None) -> str | None:
    h = report(ref, store)
    return h.get("family")


def breadth(ref: str, store: Store | None = None) -> dict:
    """Transmission breadth per generation across all versions of a report,
    plus its pivot narrators. Classical vocabulary is applied only to the
    structure it describes, and only within the indexed collections."""
    db = _db(store)
    h = report(ref, db)
    fam = h.get("family")
    if not fam:
        layers = [{"generation": n["generation"], "breadth": 1, "narrators": [n["name"]], "ids": [n["id"]],
                   "versions": 1, "total": 1, "covers_all": True}
                  for n in trace(ref, db)["routes"][0]["narrators"] if not n["id"].startswith("COMPILER:")]
        versions = [{"id": h["id"], "label": h["label"], "collection": h["collection"]}]
        pivots = [{"id": x["ids"][0], "name": x["narrators"][0]} for x in layers]
    else:
        layers = db.query("transmission_breadth", family=fam)
        versions = db.query("family_versions", family=fam)
        pivots = [p for p in db.query("pivot_narrators", family=fam) if p["pivot"]]
    # Only generations every version passes through can be a stage of the
    # report's transmission as a whole; a generation that appears in some
    # routes only (a compiler's teacher of a later generation) is not.
    graded = [l for l in layers if l["generation"] is not None and l.get("covers_all", True)]
    narrowest = min((l["breadth"] for l in graded), default=None)
    single = [l["generation"] for l in graded if l["breadth"] == 1]
    if narrowest == 1:
        profile = "gharib"
        note = (f"At generation(s) {', '.join(map(str, single))} a single narrator carries every version in "
                "these six books. Classically this is a gharib (singular) report at that stage. Gharib "
                "describes how scarce the transmission is, not whether it is reliable.")
    elif narrowest == 2:
        profile = "aziz"
        note = "Never fewer than two narrators at any generation in these six books (the classical 'aziz shape)."
    elif narrowest:
        profile = "widespread"
        note = (f"At least {narrowest} narrators at every generation in these six books. Whether that reaches "
                "tawatur is a scholarly judgement ISNAD does not make.")
    else:
        profile, note = "unknown", "Generations are not recorded for these narrators."
    return {
        "report": _report_card(h, db), "family": fam, "versions": versions,
        "collections": sorted({v["collection"] for v in versions}),
        "layers": layers, "narrowest": narrowest, "profile": profile, "note": note,
        "pivots": [{"id": p["id"], "name": p["name"], "generation": p.get("generation")} for p in pivots],
    }


def surgery(ref: str, remove: str, store: Store | None = None) -> dict:
    """Remove one narrator: which versions of the report keep a route?"""
    db = _db(store)
    h = report(ref, db)
    who = resolve_narrator(remove, db)
    fam = h.get("family")
    if fam:
        rows = db.query("chain_surgery", family=fam, remove=who["id"])
    else:
        rows = db.run(
            "MATCH (h:Hadith {id: $id}) OPTIONAL MATCH (h)-[t:THROUGH]->(:Narrator {id: $x}) "
            "RETURN h.id AS id, h.label AS label, h.routes AS routes, "
            "CASE WHEN t IS NULL THEN h.routes ELSE h.routes - size(t.routes) END AS surviving_routes, "
            "t IS NULL OR NOT t.on_all_routes AS survives", id=h["id"], x=who["id"])
    survived = [r for r in rows if r["survives"]]
    return {
        "report": _report_card(h, db), "removed": who, "versions": rows,
        "total": len(rows), "surviving": len(survived), "lost": len(rows) - len(survived),
        "routes_before": sum(r["routes"] or 0 for r in rows),
        "routes_after": sum(r["surviving_routes"] or 0 for r in rows),
    }


def dependence(narrator: str, store: Store | None = None) -> dict:
    """Corpus-wide: how many reports rest on this narrator alone?"""
    db = _db(store)
    who = resolve_narrator(narrator, db)
    row = db.query("corpus_dependence", remove=who["id"])
    out = row[0] if row else {"touched": 0, "sole_dependence": 0, "survive_by_other_routes": 0, "examples": []}
    return {"narrator": who, **{k: v for k, v in out.items() if k != "narrator"}}


def narrator(q: str, store: Store | None = None) -> dict:
    db = _db(store)
    who = resolve_narrator(q, db)
    prof = db.query("narrator_profile", id=who["id"])[0]
    teachers = db.run(
        "MATCH (t:Narrator)-[a:TAUGHT]->(n:Narrator {id: $id}) RETURN t.id AS id, t.name_en AS name, "
        "a.versions AS versions, a.evidence AS evidence, a.chronology AS chronology "
        "ORDER BY versions DESC LIMIT 12", id=who["id"])
    students = db.run(
        "MATCH (n:Narrator {id: $id})-[a:TAUGHT]->(s:Narrator) RETURN s.id AS id, s.name_en AS name, "
        "a.versions AS versions, a.evidence AS evidence, a.chronology AS chronology "
        "ORDER BY versions DESC LIMIT 12", id=who["id"])
    places = [p for p in prof["places"] if p.get("city")]
    return {"narrator": who, "grades": [g for g in prof["grades"] if g.get("critic")], "places": places,
            "teacher_count": prof["teachers"], "student_count": prof["students"],
            "top_teachers": teachers, "top_students": students}


def chronology_flags(limit: int = 20, store: Store | None = None) -> list[dict]:
    return _db(store).query("chronology_flags", limit=limit)


def critics_disagree(limit: int = 20, store: Store | None = None) -> list[dict]:
    return _db(store).query("critics_disagree", limit=limit)


def stats(store: Store | None = None) -> dict:
    return _db(store).query("stats")[0]


# ------------------------------------------------------------ for agents
# Tools an agent needs beyond the gate: the exact stored text of a report,
# a search by topic, the named grades side by side, the versions of a
# report, and how two narrators are connected. Every answer comes from the
# store; nothing is generated.

def get_report(ref: str, store: Store | None = None) -> dict:
    """One report as stored: citation, links, whose words, the Arabic matn
    and full text, English where checked, named grades, the compiler's note."""
    db = _db(store)
    card = _report_card(report(ref, db), db)
    ms, me = card.get("matn_start"), card.get("matn_end")
    text = card.get("text_ar") or ""
    card["matn_ar"] = text[ms:me] if ms is not None and ms >= 0 else text
    card["links"] = {"sunnah.com": card.pop("cite_url", None), "source page": card.pop("url", None)}
    return card


_TOPIC_PARTICLES = {"bint", "ibn", "bin", "abu", "abi", "umm", "ابن", "بن", "بنت", "ابو", "ابي", "ام"}
_TOPIC_BOOKS = {"bukhari": "SB", "muslim": "SM", "dawud": "SD", "dawood": "SD", "daud": "SD", "tirmidhi": "JT",
                "tirmizi": "JT", "nasai": "SN", "majah": "IM", "sunan": None, "sahih": None, "hadith": None}


def topic_search(words: str, limit: int = 5, store: Store | None = None) -> dict:
    """Reports that share a description's words ("asma bint abu bakr face and
    hands"), ranked by how many of its topic words they hold. Not a
    verification: use the gate for a quotation."""
    from .verify import _AR_STOP, _EN_STOP  # local: verify imports this module lazily

    db = _db(store)
    ar = bool(_ARABIC.search(words))
    tokens = fold(words).split() if ar else re.findall(r"[a-z]+", re.sub(r"[’']", "", words.lower()))
    book, terms = None, []
    for t in tokens:
        if t in _TOPIC_BOOKS:
            book = _TOPIC_BOOKS[t] or book
            continue
        if t in (_AR_STOP if ar else _EN_STOP) or t in _TOPIC_PARTICLES or len(t) < 2 or t in terms:
            continue
        terms.append(t)
    if not terms:
        return {"query": words, "results": []}
    field = "matn_fold" if ar else "text_en"
    rows = db.query("search_matn_ar" if ar else "search_text_en", q=" ".join(terms), limit=40)

    def stem(w):
        return w if ar else re.sub(r"(es|s)$", "", w)

    want = [stem(t) for t in terms]

    def score(item):
        i, row = item
        words_in = fold(row[field]).split() if ar else re.findall(r"[a-z]+", (row[field] or "").lower())
        have = {stem(w) for w in words_in}
        boost = 0.5 if book and row["id"].startswith(book + "-") else 0
        return (-(sum(w in have for w in want) + boost), i)

    ranked = [r for _, r in sorted(enumerate(rows), key=score)][:limit]
    return {"query": words, "language": "ar" if ar else "en", "topic_words": terms, "results": [
        {"id": r["id"], "label": r["label"], "text": (r[field] or "")[:240],
         "grades": [{"scholar": g["scholar"], "grade": g["grade"], "source": g["source"]}
                    for g in report_grades(r["id"], db)]} for r in ranked]}


def report_versions(ref: str, store: Store | None = None) -> dict:
    """Every version of a report across the six books with its first
    transmitters and its named grades: where the versions agree or differ."""
    db = _db(store)
    h = report(ref, db)
    fam = h.get("family")
    rows = db.query("family_versions", family=fam) if fam else [
        {"id": h["id"], "label": h["label"], "collection": h["collection"], "routes": h.get("routes")}]
    out = []
    for v in rows:
        roots = db.run("MATCH (:Hadith {id: $id})-[r:ROOT]->(n:Narrator) RETURN DISTINCT n.name_en AS name", id=v["id"])
        out.append({"id": v["id"], "label": v["label"], "collection": v["collection"], "routes": v.get("routes"),
                    "first_transmitters": [r["name"] for r in roots],
                    "grades": [{"scholar": g["scholar"], "grade": g["grade"]} for g in report_grades(v["id"], db)]})
    return {"report": h["label"], "family": fam, "versions": out}


def scholars_differ(collection: str | None = None, limit: int = 20, store: Store | None = None) -> dict:
    """Reports where named graders disagree (sound for one, weak for another)."""
    db = _db(store)
    code = None
    if collection:
        code = collection.upper() if collection.upper() in COLLECTION_ALIASES else _ALIAS.get(collection.lower())
    rows = db.query("scholars_differ", collection=code, limit=limit)
    return {"collection": code, "shown": len(rows), "reports": rows,
            "note": "Each grade is the named scholar's, as printed on sunnah.com or islamicurdubooks.com."}


def transmission_path(teacher: str, student: str, max_steps: int = 8, store: Store | None = None) -> dict:
    """The shortest chain of stated teacher -> student links from one narrator
    down to another, walked one step at a time in Relate. Only links some
    chain's own text states are used, never reconstructed ones."""
    db = _db(store)
    a, b = resolve_narrator(teacher, db), resolve_narrator(student, db)
    parent = {a["id"]: None}
    frontier = [a["id"]]
    for _ in range(max_steps):
        if b["id"] in parent or not frontier:
            break
        rows = db.run("MATCH (t:Narrator)-[x:TAUGHT]->(s:Narrator) WHERE t.id IN $ids AND NOT x.reconstructed_only "
                      "RETURN t.id AS t, s.id AS s", ids=frontier)
        nxt = []
        for r in rows:
            if r["s"] not in parent:
                parent[r["s"]] = r["t"]
                nxt.append(r["s"])
        frontier = nxt
    if b["id"] not in parent:
        return {"from": a["name"], "to": b["name"], "path": None,
                "note": f"No chain of stated links within {max_steps} steps."}
    ids, x = [], b["id"]
    while x:
        ids.append(x)
        x = parent[x]
    ids.reverse()
    steps = []
    for t, s in zip(ids, ids[1:]):
        e = db.one("MATCH (t:Narrator {id: $t})-[x:TAUGHT]->(s:Narrator {id: $s}) "
                   "RETURN t.name_en AS teacher, s.name_en AS student, x.evidence AS evidence, "
                   "x.chronology AS chronology, x.stated_versions AS reports", t=t, s=s)
        ex = db.one("MATCH (:Narrator {id: $t})-[r:TRANSMITTED]->(:Narrator {id: $s}) WHERE NOT r.reconstructed "
                    "RETURN r.hadith AS id LIMIT 1", t=t, s=s)
        label = ex and db.one("MATCH (h:Hadith {id: $id}) RETURN h.label AS label", id=ex["id"])
        steps.append({**e, "for_example": label and label["label"]})
    return {"from": a["name"], "to": b["name"], "steps": len(steps), "path": steps}


def shared_links(a: str, b: str, limit: int = 15, store: Store | None = None) -> dict:
    """Teachers and students two narrators have in common, by stated links."""
    db = _db(store)
    x, y = resolve_narrator(a, db), resolve_narrator(b, db)
    teachers = db.run(
        "MATCH (t:Narrator)-[p:TAUGHT]->(:Narrator {id: $a}), (t)-[q:TAUGHT]->(:Narrator {id: $b}) "
        "WHERE NOT p.reconstructed_only AND NOT q.reconstructed_only "
        "RETURN t.name_en AS name, p.versions AS reports_to_a, q.versions AS reports_to_b "
        "ORDER BY p.versions + q.versions DESC LIMIT $limit", a=x["id"], b=y["id"], limit=limit)
    students = db.run(
        "MATCH (:Narrator {id: $a})-[p:TAUGHT]->(s:Narrator), (:Narrator {id: $b})-[q:TAUGHT]->(s) "
        "WHERE NOT p.reconstructed_only AND NOT q.reconstructed_only "
        "RETURN s.name_en AS name, p.versions AS reports_from_a, q.versions AS reports_from_b "
        "ORDER BY p.versions + q.versions DESC LIMIT $limit", a=x["id"], b=y["id"], limit=limit)
    return {"a": x["name"], "b": y["name"], "common_teachers": teachers, "common_students": students}
