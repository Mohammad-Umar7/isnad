"""Step 6: write everything into one Relate store, data/isnad/.

Why a directory store: the store *is* the deliverable, and it lives in git.
Relate's directory mode checkpoints to sharded Parquet files plus a small
manifest, so the whole graph is ~80 MB with no file near GitHub's 100 MB
limit, and a rebuild shows up as a reviewable diff of the manifest. (Set
ISNAD_STORE=path/to/isnad.rl to write the same graph as a single-file bundle
instead; the release page ships one.) The directory holds 34,457
reports, 6,786 narrators, every transmission hop and every evidence label,
so a reviewer can open it with the `relate` CLI, the Python package, or
`relate serve --mcp` and ask their own Cypher questions. No server, no
import step, nothing to configure.

Graph model (see docs/GRAPH_MODEL.md for the full picture):

  (:Collection)<-[:COMPILED]-(:Compiler)
  (:Hadith)-[:IN_COLLECTION]->(:Collection)
  (:Hadith)-[:VERSION_OF]->(:Family)            parallel versions of one report
  (:Hadith)-[:PARALLEL {containment}]->(:Hadith)
  (:Hadith)-[:ROOT {route}]->(:Narrator)        first transmitter of each route
  (:Hadith)-[:THROUGH {routes}]->(:Narrator)    which of the report's routes
                                                each narrator sits on
  (:Narrator)-[:TRANSMITTED {hadith, route, kind, via}]->(:Narrator|:Compiler)
                                                one hop of one chain, read from the
                                                Arabic isnad (pipeline/isnad_parse.py)
  (:Narrator)-[:CORROBORATES {kind}]->(:Hadith) a narrator the compiler names after
                                                the chain, never drawn as a hop
  (:Hadith)-[:REFERS_TO]->(:Hadith)             "with this isnad": no wording of its own
  (:Narrator)-[:TAUGHT {evidence, versions}]->(:Narrator)
                                                every hop aggregated, with its
                                                evidence level and chronology
  (:Narrator)-[:GRADED {raw, rank}]->(:Critic)  Ibn Hajar, al-Dhahabi
  (:Hadith)-[:GRADED {grade, class, source}]->(:Critic)
                                                al-Albani, Zubair Ali Za'i, Darussalam
                                                (the four Sunan, as sunnah.com and
                                                islamicurdubooks.com print them)
  (:Narrator)-[:LIVED_IN|DIED_IN|TRAVELLED_TO]->(:City)
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from isnad.arabic import fold  # noqa: E402
from gazetteer import lookup, split_places  # noqa: E402
from isnad.matn import normalise_text  # noqa: E402
from translit import transliterate  # noqa: E402

import relate  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
STORE = Path(os.environ.get("ISNAD_STORE", ROOT / "data" / "isnad"))
BATCH = 2000

CRITICS = [
    # grade narrators
    {"id": "ibn_hajar", "name": "Ibn Hajar al-Asqalani", "name_ar": "ابن حجر العسقلاني", "died_ah": 852,
     "work": "Taqrib al-Tahdhib", "grades": "narrators"},
    {"id": "dhahabi", "name": "al-Dhahabi", "name_ar": "الذهبي", "died_ah": 748, "work": "al-Kashif",
     "grades": "narrators"},
    # grade reports of the four Sunan: as sunnah.com shows them
    # (pipeline/sunnah_grades.py) and as islamicurdubooks.com, the source of
    # our texts, shows them (pipeline/urdubooks_grades.py)
    {"id": "albani", "name": "al-Albani", "name_ar": "الألباني", "died_ah": 1420,
     "work": "his grading of the four Sunan (Sahih and Da'if Sunan), as shown on sunnah.com and "
             "islamicurdubooks.com", "grades": "reports"},
    {"id": "zubair_ali_zai", "name": "Zubair Ali Za'i", "name_ar": "زبير علي زئي", "died_ah": 1435,
     "work": "his grading of the four Sunan (Hafiz Zubair Ali Za'i), as shown on islamicurdubooks.com",
     "grades": "reports"},
    {"id": "darussalam", "name": "Darussalam", "name_ar": "دار السلام", "died_ah": None,
     "work": "the grading printed in Darussalam's English editions of Jami at-Tirmidhi, Sunan an-Nasa'i "
             "and Sunan Ibn Majah, as shown on sunnah.com", "grades": "reports"},
]


def load(name):
    with (DERIVED / name).open(encoding="utf-8") as f:
        return [json.loads(l) for l in f]


REFERENCES = ROOT / "data" / "references" / "sunnah_com.tsv"


def load_references() -> dict[str, dict]:
    """Citable numbers from pipeline/references.py (committed TSV)."""
    if not REFERENCES.exists():
        print(f"  !! {REFERENCES.relative_to(ROOT)} missing: run pipeline/references.py; "
              "labels fall back to the source's own numbering")
        return {}
    lines = REFERENCES.read_text(encoding="utf-8").splitlines()
    cols = lines[0].split("\t")
    return {r["id"]: r for r in (dict(zip(cols, l.split("\t"))) for l in lines[1:] if l)}


GRADES = ROOT / "data" / "references" / "sunnah_grades.tsv"


_DATE_FILE = ROOT / "data" / "references" / "date_corrections.json"
DATE_FIXES = ({k: v for k, v in json.loads(_DATE_FILE.read_text(encoding="utf-8")).items() if not k.startswith("_")}
              if _DATE_FILE.exists() else {})

URDU_GRADES = ROOT / "data" / "references" / "urdubooks_grades.tsv"


def load_urdu_grades() -> list[dict]:
    """al-Albani's and Zubair Ali Za'i's verdicts as islamicurdubooks.com
    prints them under the very page our report was taken from."""
    if not URDU_GRADES.exists():
        print(f"  !! {URDU_GRADES.relative_to(ROOT)} missing: run pipeline/urdubooks_grades.py")
        return []
    lines = URDU_GRADES.read_text(encoding="utf-8").splitlines()
    cols = lines[0].split("	")
    return [dict(zip(cols, l.split("	"))) for l in lines[1:] if l]


def load_grades() -> list[dict]:
    """A named scholar's grade per report of the four Sunan, from
    pipeline/sunnah_grades.py (committed TSV). ISNAD grades nothing itself."""
    if not GRADES.exists():
        print(f"  !! {GRADES.relative_to(ROOT)} missing: run pipeline/sunnah_grades.py; no report grades")
        return []
    lines = GRADES.read_text(encoding="utf-8").splitlines()
    cols = lines[0].split("\t")
    return [dict(zip(cols, l.split("\t"))) for l in lines[1:] if l]


def english(h: dict, rf: dict) -> str | None:
    """The English text used for display and for the English gate.

    The source carries two English texts. Its short matn text is attached to
    the neighbouring hadith for about 6% of al-Bukhari (Bukhari 3 holds the
    text of Bukhari 4), so it is not used. The full text ("Narrated X: ...")
    is used only where pipeline/references.py found it to match the same
    hadith on sunnah.com; an English text that cannot be shown to belong to
    its hadith is left out rather than shown."""
    full = h.get("full_en")
    try:
        ok = float(rf.get("en_match") or 0) >= 0.6
    except ValueError:
        ok = False
    return full if full and ok else None


# Whose words a report records, from the source's hadith type. Reports the
# source does not mark stay None: the type is never guessed.
TYPES = {"مرفوع": "marfu", "موقوف": "mawquf", "مقطوع": "maqtu", "قدسي": "qudsi"}


# The compiler's own remark after a report ("قال أبو داود: هذا مرسل ..."),
# kept verbatim: it is the book's own word on the report, often on its chain.
# Only the compilers whose remarks open this way are read; in Muslim and Ibn
# Majah the same formula introduces a later transmitter of the book.
COMPILER_KUNYA = {"SD": "ابو داود", "JT": "ابو عيسى", "SN": "ابو عبد الرحمن", "SB": "ابو عبد الله"}
_HARAKAT = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")


def compiler_note(text: str, collection: str, after: int) -> str | None:
    """The compiler's remark after the matn, verbatim, or None."""
    kunya = COMPILER_KUNYA.get(collection)
    if not kunya or not text:
        return None
    # strip diacritics while keeping a map back to the original text
    plain, where = [], []
    for i, ch in enumerate(text):
        if _HARAKAT.match(ch):
            continue
        plain.append({"أ": "ا", "إ": "ا", "آ": "ا"}.get(ch, ch))
        where.append(i)
    plain = "".join(plain)
    start = next((k for k, i in enumerate(where) if i >= max(after, 0)), len(plain))
    m = re.compile(r"قال\s+" + kunya.replace(" ", r"\s+")).search(plain, start)
    if not m:
        return None
    note = text[where[m.start()]:].strip()
    return note if len(note) <= 320 else note[:320].rsplit(" ", 1)[0] + " …"


def report_type(type_ar: str | None) -> str | None:
    if not type_ar:
        return None
    kinds = {TYPES[k] for k in TYPES if k in type_ar}
    if not kinds:
        return None
    if kinds == {"marfu", "mawquf"}:
        return "mixed"
    return kinds.pop() if len(kinds) == 1 else "mixed"


def batched(rows, size=BATCH):
    for i in range(0, len(rows), size):
        yield rows[i : i + size]


def run(db, query, rows=None, label=""):
    t = time.time()
    if rows is None:
        db.execute(query)
        return
    for chunk in batched(rows):
        db.execute(query, {"rows": chunk})
    print(f"  {label:<34} {len(rows):>8,}  {time.time() - t:5.1f}s")


def chronology(t: dict, s: dict, stated: bool):
    """Can a student have heard from a teacher, judged on the recorded years?

    Years are intervals (the dictionaries give several opinions, decades,
    "after 90"): a flag is raised only when *every* recorded opinion rules
    the hearing out, and only for hops stated in a chain's own text, never
    for a hop the pipeline reconstructed (that would be a question about the
    reconstruction, not about the narrators).
    'impossible'  the student's earliest birth is after the teacher's latest
                  death (and the student's birth year is not contradicted by
                  three or more of his listed teachers)
    'implausible' even the most favourable reading puts the student's death
                  more than a century after the teacher's
    'tight'       80-100 years apart on the most favourable reading
    'ok'          otherwise; 'unknown' when a year is missing."""
    t_max = t.get("death_max")
    s_min_death = s.get("death_min")
    s_birth = s.get("birth_min")
    if stated and s_birth is not None and t_max is not None and s_birth > t_max and (s.get("birth_conflicts") or 0) < 3:
        return "impossible", (s_min_death - t_max) if s_min_death is not None else None
    if t_max is None or s_min_death is None:
        return "unknown", None
    gap = s_min_death - t_max
    if gap > 100 and stated:
        return "implausible", gap
    if gap > 80:
        return "tight", gap
    return "ok", gap


def interval(sh_year, a: dict | None, key: str) -> tuple:
    """(min, max) over SemanticHadith's year and the dictionary's opinions."""
    vals = [v for v in (sh_year, (a or {}).get(f"{key}_min"), (a or {}).get(f"{key}_max")) if v is not None]
    return (min(vals), max(vals)) if vals else (None, None)


def main() -> int:
    t0 = time.time()
    collections = json.loads((DERIVED / "collections.json").read_text(encoding="utf-8"))
    hadith = load("hadith.jsonl")
    matn = {m["id"]: m for m in load("matn.jsonl")}
    chapters = {c["id"]: c for c in load("chapters.jsonl")}
    families = load("families.jsonl")
    parallels = load("parallels.jsonl")
    hops = load("hops.jsonl")
    sh = load("narrators_sh.jsonl")
    ar = {r["ar_id"]: r for r in load("narrators_ar.jsonl")}
    links = {l["sh_id"]: l for l in load("narrator_links.jsonl")}

    if STORE.exists():
        STORE.unlink() if STORE.is_file() else shutil.rmtree(STORE)
    db = relate.connect(str(STORE))
    print(f"Building {STORE}")

    for stmt in [
        "CREATE INDEX hadith_id FOR (h:Hadith) ON (h.id)",
        "CREATE INDEX narrator_id FOR (n:Narrator) ON (n.id)",
        "CREATE INDEX family_id FOR (f:Family) ON (f.id)",
        "CREATE INDEX collection_code FOR (c:Collection) ON (c.code)",
        "CREATE INDEX compiler_id FOR (c:Compiler) ON (c.id)",
        "CREATE INDEX city_key FOR (c:City) ON (c.key)",
        "CREATE INDEX critic_id FOR (c:Critic) ON (c.id)",
        "CREATE INDEX hadith_ref FOR (h:Hadith) ON (h.ref)",
        "CREATE INDEX hadith_cite FOR (h:Hadith) ON (h.cite)",
        "CREATE INDEX hadith_cite_base FOR (h:Hadith) ON (h.cite_base)",
    ]:
        db.execute(stmt)

    # ---------------------------------------------------------------- nodes
    run(db, "UNWIND $rows AS r CREATE (:Collection {code: r.code, name: r.name, name_ar: r.name_ar, "
            "compiler: r.compiler, died_ah: r.died_ah, ord: r.order})", collections, "collections")
    run(db, "UNWIND $rows AS r MATCH (c:Collection {code: r.code}) "
            "CREATE (:Compiler {id: 'COMPILER:' + r.code, name: r.compiler, died_ah: r.died_ah, collection: r.code})"
            "-[:COMPILED]->(c)", collections, "compilers")
    run(db, "UNWIND $rows AS r CREATE (:Critic {id: r.id, name: r.name, name_ar: r.name_ar, "
            "died_ah: r.died_ah, work: r.work, grades: r.grades})", CRITICS, "critics")

    # narrators ------------------------------------------------------------
    traffic = Counter()
    versions_through = defaultdict(set)
    for h in hops:
        traffic[h["teacher"]] += 1
        versions_through[h["teacher"]].add(h["hadith"])
    narrator_rows, graded, placed, cities = [], [], [], {}
    for n in sh:
        link = links.get(n["id"], {})
        a = ar.get(link.get("ar_id")) if link.get("ar_id") is not None else None
        popular = link.get("name_ar_fix") or n["popular_name"]
        en, exact = transliterate(popular or n["name_ar"])
        en = link.get("name_en") or en
        exact = link.get("name_en_exact", exact)
        # the year shown: the dictionary's chosen opinion (Ibn Hajar's where he
        # states one), else SemanticHadith's; the interval keeps every opinion
        if a and a.get("death_year") is not None:
            death, death_src = a["death_year"], "AR-Sanad: " + (a.get("death_basis") or "")
        elif n["death_year"]:
            death, death_src = n["death_year"], "SemanticHadith"
        else:
            death, death_src = None, None
        d_min, d_max = interval(n["death_year"], a, "death")
        b_min, b_max = interval(None, a, "birth")
        # the generation shown: Ibn Hajar's tabaqa (Taqrib al-Tahdhib) where the
        # narrator is linked to his entry, SemanticHadith's own number otherwise.
        # They agree for 89% of linked narrators; where they differ the classical
        # reference wins (Yahya ibn Sa'id al-Ansari is "of the fifth", where
        # SemanticHadith has 6; those who saw the Prophet as children, "lahu
        # ru'ya", are of Ibn Hajar's first). The chain parser ran on
        # SemanticHadith's numbers, kept as generation_sh.
        tabaqa = (a or {}).get("tabaqa")
        gen = tabaqa if tabaqa is not None else n["generation"]
        row = {
            "id": n["id"], "num": n["num"], "name_ar": n["name_ar"], "popular_name": popular,
            "name_en": en, "name_en_exact": exact, "name_en_disambig": link.get("name_en_disambig"),
            "teknonym": n["teknonym"], "title": n["title"],
            "lineage": n["lineage"], "generation": gen, "generation_sh": n["generation"],
            "generation_source": "Ibn Hajar" if tabaqa is not None else ("SemanticHadith" if gen is not None else None),
            "death_year": death,
            "death_year_source": death_src, "death_min": d_min, "death_max": d_max,
            "death_text": (a or {}).get("death_text"),
            "birth_year": (a or {}).get("birth_year"), "birth_min": b_min, "birth_max": b_max,
            "birth_text": (a or {}).get("birth_text"), "birth_conflicts": (a or {}).get("birth_conflicts"),
            "tabaqa": (a or {}).get("tabaqa"),
            "residence": n["residence"], "ar_id": link.get("ar_id"),
            "link_confidence": link.get("confidence", "none"), "link_score": link.get("score"),
            "versions": len(versions_through.get(n["id"], ())), "url": n["url"],
            "name_fold": fold(" ".join(x for x in (n["popular_name"], n["name_ar"], n["teknonym"]) if x)),
            "companion": gen == 1,
        }
        for key, critic in (("grade_ibn_hajar", "ibn_hajar"), ("grade_dhahabi", "dhahabi")):
            g = (a or {}).get(key)
            row[f"rank_{critic}"] = g["rank"] if g else None
            row[f"grade_{critic}"] = g["raw"] if g else None
            row[f"label_{critic}"] = g["label"] if g else None
            row[f"mixed_{critic}"] = bool(g and g.get("mixed"))
            row[f"disputed_{critic}"] = bool(g and g.get("disputed_companion"))
            if g:
                graded.append({"n": n["id"], "c": critic, "raw": g["raw"], "rank": g["rank"], "label": g["label"],
                               "disputed": g["disputed_companion"], "link": link.get("confidence"),
                               "mixed": bool(g.get("mixed")), "contested": bool(g.get("contested")),
                               "verdict": g.get("verdict"), "rank_min": g.get("rank_min"),
                               "rank_max": g.get("rank_max")})
        fix = DATE_FIXES.get(n["id"])
        if fix:
            # a demonstrably wrong year, corrected by hand: a stated range, or unknown
            row.update({k: v for k, v in fix.items() if k in (
                "death_year", "death_min", "death_max", "birth_year", "birth_min", "birth_max")})
            row["death_year_source"] = "corrected by hand: " + fix["why"]
        narrator_rows.append(row)

        def add_places(rel, raws):
            for raw in raws:
                hit = lookup(raw)
                if not hit:
                    continue
                key, en_name, lat, lon, kind = hit
                cities[key] = {"key": key, "name": en_name, "name_ar": raw, "lat": lat, "lon": lon, "kind": kind}
                placed.append({"n": n["id"], "c": key, "rel": rel})

        # primary city: where the narrator settled. A recorded residence that is
        # also the recorded place of death wins (Abu Hurayra: Yemen by origin,
        # Medina by residence and death); otherwise the first recognised
        # residence, SemanticHadith's record before the dictionary's.
        lived = [h for h in (lookup(x) for x in split_places(n["residence"]) + ((a or {}).get("lived") or [])) if h]
        died = {h[0] for h in (lookup(x) for x in split_places(n["death_place"]) + ((a or {}).get("died_in") or [])) if h}
        settled = [h for h in lived if h[0] in died]
        pick = (settled or lived or [lookup(x) for x in split_places(n["death_place"]) if lookup(x)] or [None])[0]
        if pick:
            row["city"] = pick[0]
        add_places("LIVED_IN", split_places(n["residence"]) + ((a or {}).get("lived") or []))
        add_places("DIED_IN", split_places(n["death_place"]) + ((a or {}).get("died_in") or []))
        add_places("TRAVELLED_TO", (a or {}).get("travelled") or [])

    run(db, "UNWIND $rows AS r CREATE (n:Narrator) SET n = r", narrator_rows, "narrators")
    run(db, "UNWIND $rows AS r MATCH (n:Narrator {id: r.n}), (c:Critic {id: r.c}) "
            "CREATE (n)-[:GRADED {raw: r.raw, rank: r.rank, label: r.label, disputed_companion: r.disputed, "
            "link_confidence: r.link, mixed: r.mixed, contested: r.contested, verdict: r.verdict, "
            "rank_min: r.rank_min, rank_max: r.rank_max}]->(c)", graded, "grades (GRADED)")
    run(db, "UNWIND $rows AS r CREATE (c:City) SET c = r", list(cities.values()), "cities")
    dedup = {(p["n"], p["c"], p["rel"]): p for p in placed}
    for rel in ("LIVED_IN", "DIED_IN", "TRAVELLED_TO"):
        rows = [p for p in dedup.values() if p["rel"] == rel]
        run(db, f"UNWIND $rows AS r MATCH (n:Narrator {{id: r.n}}), (c:City {{key: r.c}}) CREATE (n)-[:{rel}]->(c)",
            rows, f"places ({rel})")

    # reports --------------------------------------------------------------
    recon = set()
    roots: dict[str, dict[int, str]] = defaultdict(dict)  # report -> route -> first transmitter
    route_hops: dict[str, dict[int, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for h in hops:
        route_hops[h["hadith"]][h["route"]].append(h)
        if h["reconstructed"]:
            recon.add(h["hadith"])
        if h["pos"] == 0:
            roots[h["hadith"]][h["route"]] = h["teacher"]
    # Each route id is one complete recorded route (see pipeline/routes.py).
    # Record, per report, which routes each narrator sits on so the graph can
    # answer "which routes pass through this narrator?" by plain traversal:
    # (:Hadith)-[:THROUGH {routes}]->(:Narrator).
    routes: dict[str, list[list[str]]] = {}
    for hid, by_route in route_hops.items():
        routes[hid] = []
        for k in sorted(by_route):
            ordered = sorted(by_route[k], key=lambda x: x["pos"])
            routes[hid].append([x["teacher"] for x in ordered])
    through = []
    for hid, rs in routes.items():
        on: dict[str, list[int]] = defaultdict(list)
        depth: dict[str, int] = {}
        for i, path in enumerate(rs):
            for pos, n in enumerate(path):
                if i not in on[n]:
                    on[n].append(i)
                depth[n] = min(depth.get(n, pos), pos)
        for n, idx in on.items():
            through.append({"h": hid, "n": n, "routes": idx, "on_all": len(idx) == len(rs), "pos": depth[n]})
    coll_name = {c["code"]: c["name"] for c in collections}
    refs = load_references()
    hadith_rows = []
    for h in hadith:
        m = matn.get(h["id"], {})
        ch = chapters.get(h["chapter"], {})
        # display text: entities decoded, leaked markup removed, doubled isnad
        # verbs collapsed; matn offsets from families.py refer to this text
        text_ar = normalise_text(h["text_ar"])
        start = int(m["matn_start"]) if m.get("matn_start") not in (None, "") else -1
        end = int(m["matn_end"]) if m.get("matn_end") not in (None, "") else -1
        rf = refs.get(h["id"]) or {}
        cite = rf.get("cite") or None
        base = re.match(r"\d+", cite).group() if cite and cite[0].isdigit() else None
        kind = report_type(h.get("type_ar"))
        hadith_rows.append({
            "id": h["id"], "collection": h["collection"], "ref": f"{h['collection']}:{h['ref']}",
            "number": h["ref"], "seq": h["seq"],
            # the citable label (sunnah.com numbering); the source's own
            # Shamela number stays in `number` / `shamela`
            "label": rf.get("label") or f"{coll_name[h['collection']]} {h['ref']}",
            "cite": f"{h['collection']}:{cite}" if cite else None,
            "cite_base": f"{h['collection']}:{base}" if base else None,
            "cite_url": rf.get("url") or None, "shamela": rf.get("shamela") or None,
            "chapter_en": ch.get("title_en"), "chapter_ar": ch.get("title_ar"),
            "type": kind, "elevated": kind in ("marfu", "qudsi", "mixed"), "type_ar": h.get("type_ar"),
            "text_ar": text_ar,
            "matn_start": start, "matn_end": end if start >= 0 else -1,
            # empty when the record has no wording of its own (a "bi-hadha
            # al-isnad" pointer back to an earlier record): never searched
            "matn_fold": m.get("matn_fold") or None, "no_matn": m.get("no_matn"),
            "refers_to": m.get("refers_to"), "text_en": english(h, rf),
            "compiler_note": compiler_note(text_ar, h["collection"], end if start >= 0 else -1),
            "text_en_source": "full" if english(h, rf) else None,
            "url": h["url"], "family": m.get("family"), "chain_len": h.get("chain_len", 0),
            "routes": len(routes.get(h["id"], ())), "reconstructed": h["id"] in recon,
        })
    run(db, "UNWIND $rows AS r CREATE (h:Hadith) SET h = r", hadith_rows, "reports (Hadith)")
    run(db, "UNWIND $rows AS r MATCH (h:Hadith {id: r.id}), (c:Collection {code: r.collection}) "
            "CREATE (h)-[:IN_COLLECTION]->(c)", hadith_rows, "IN_COLLECTION")
    # a record with no wording of its own ("with this isnad, the same")
    # points back at the record whose wording it shares
    refers = [{"a": r["id"], "b": r["refers_to"]} for r in hadith_rows if r.get("refers_to")]
    run(db, "UNWIND $rows AS r MATCH (a:Hadith {id: r.a}), (b:Hadith {id: r.b}) CREATE (a)-[:REFERS_TO]->(b)",
        refers, "REFERS_TO")
    # a named scholar's grade of the report (the four Sunan), as sunnah.com
    # prints it: the words as printed, who said them, and where to check
    url = {r["id"]: r["cite_url"] for r in hadith_rows}
    # al-Albani on Abu Dawud is printed on both sites; they agree on 99.9%.
    # Where they disagree (5 reports, Abu Dawud 481-498) both are kept, each
    # with its source, so the reader sees his grade and that one site errs.
    urdu_albani = {g["id"]: g["class"] for g in load_urdu_grades() if g["by"] == "albani"}
    conflict = {g["id"] for g in load_grades() if g["by"] == "albani" and g["id"] in urdu_albani
                and urdu_albani[g["id"]] != g["class"] and "other" not in (g["class"], urdu_albani[g["id"]])
                and "mixed" not in (g["class"], urdu_albani[g["id"]])}
    print(f"  al-Albani's two sources disagree on {len(conflict)} reports: both shown, with their source")
    report_grades = [{"h": g["id"], "c": g["by"], "grade": g["grade"], "cls": g["class"], "url": url.get(g["id"])}
                     for g in load_grades()]
    run(db, "UNWIND $rows AS r MATCH (h:Hadith {id: r.h}), (c:Critic {id: r.c}) "
            "CREATE (h)-[:GRADED {grade: r.grade, class: r.cls, source: 'sunnah.com', url: r.url}]->(c)",
        report_grades, "report grades (GRADED, sunnah.com)")
    # al-Albani and Zubair Ali Za'i as islamicurdubooks.com prints them under
    # the page each report came from (Arabic, verbatim; Za'i's reasons kept
    # as `detail`). al-Albani on Sunan Abi Dawud is already there from
    # sunnah.com (the two agree: docs/AUDIT.md), so it is not added twice.
    have = {(g["h"], g["c"]) for g in report_grades}
    src = {r["id"]: r["url"] for r in hadith_rows}
    urdu = [{"h": g["id"], "c": g["by"], "grade": g["grade"], "detail": g.get("detail") or None, "cls": g["class"],
             "url": src.get(g["id"])} for g in load_urdu_grades()
            if (g["id"], g["by"]) not in have or (g["by"] == "albani" and g["id"] in conflict)]
    run(db, "UNWIND $rows AS r MATCH (h:Hadith {id: r.h}), (c:Critic {id: r.c}) "
            "CREATE (h)-[:GRADED {grade: r.grade, detail: r.detail, class: r.cls, source: 'islamicurdubooks.com', "
            "lang: 'ar', url: r.url}]->(c)", urdu, "report grades (GRADED, islamicurdubooks.com)")
    # one ROOT per route: a report can be transmitted from more than one
    # Companion (al-Bukhari 3207: Abu Hurayra and Malik ibn Sa'sa'a)
    partial = {(h["hadith"], h["route"]) for h in hops if h.get("partial")}
    root_rows = [{"h": k, "n": n, "route": r, "partial": (k, r) in partial} for k, by in roots.items() for r, n in by.items()]
    run(db, "UNWIND $rows AS r MATCH (h:Hadith {id: r.h}), (n:Narrator {id: r.n}) "
            "CREATE (h)-[:ROOT {route: r.route, partial: r.partial}]->(n)", root_rows, "ROOT (per route)")
    run(db, "UNWIND $rows AS r MATCH (h:Hadith {id: r.h}), (n:Narrator {id: r.n}) "
            "CREATE (h)-[:THROUGH {routes: r.routes, on_all_routes: r.on_all, pos: r.pos}]->(n)",
        through, "THROUGH")

    fam_rows = [{"id": f["id"], "size": f["size"], "collections": f["collections"],
                 "n_collections": len(f["collections"]), "first": f["members"][0],
                 "companions": f.get("companions"), "attached": f.get("attached") or []} for f in families]
    run(db, "UNWIND $rows AS r CREATE (f:Family) SET f = r", fam_rows, "families")
    vo = [{"h": m, "f": f["id"]} for f in families for m in f["members"]]
    run(db, "UNWIND $rows AS r MATCH (h:Hadith {id: r.h}), (f:Family {id: r.f}) CREATE (h)-[:VERSION_OF]->(f)",
        vo, "VERSION_OF")
    run(db, "UNWIND $rows AS r MATCH (a:Hadith {id: r.a}), (b:Hadith {id: r.b}) "
            "CREATE (a)-[:PARALLEL {containment: r.containment, jaccard: r.jaccard, shared: r.shared, "
            "cross_collection: r.cross}]->(b)", parallels, "PARALLEL")

    # transmission hops ----------------------------------------------------
    coll_of = {h["id"]: h["collection"] for h in hadith}
    # kind: "heard" (a stated hearing) or "muallaq" (the compiler cites the
    # narrator without a chain to him); inherited: taken from the record a
    # "bi-hadha al-isnad" note points back to; partial: the text stops short
    # of the report's origin. Older hops.jsonl files lack them.
    for h in hops:
        h.setdefault("kind", "heard")
        h.setdefault("inherited", False)
        h.setdefault("partial", False)
        h.setdefault("via", "text")
        h.setdefault("inherited_from", None)
    to_narr = [dict(h, c=coll_of[h["hadith"]]) for h in hops if not h["student"].startswith("COMPILER:")]
    to_comp = [dict(h, c=coll_of[h["hadith"]]) for h in hops if h["student"].startswith("COMPILER:")]
    run(db, "UNWIND $rows AS r MATCH (t:Narrator {id: r.teacher}), (s:Narrator {id: r.student}) "
            "CREATE (t)-[:TRANSMITTED {hadith: r.hadith, route: r.route, pos: r.pos, collection: r.c, "
            "reconstructed: r.reconstructed, kind: r.kind, inherited: r.inherited, partial: r.partial, "
            "via: r.via, inherited_from: r.inherited_from}]->(s)",
        to_narr, "TRANSMITTED (narrator)")
    run(db, "UNWIND $rows AS r MATCH (t:Narrator {id: r.teacher}), (s:Compiler {id: r.student}) "
            "CREATE (t)-[:TRANSMITTED {hadith: r.hadith, route: r.route, pos: r.pos, collection: r.c, "
            "reconstructed: r.reconstructed, kind: r.kind, inherited: r.inherited, partial: r.partial, "
            "via: r.via, inherited_from: r.inherited_from}]->(s)",
        to_comp, "TRANSMITTED (compiler)")

    # narrators the compiler names after the chain ("Salih, Yunus and Ma'mar
    # also related it from al-Zuhri"): corroborations, never hops
    corr_path = DERIVED / "corroborations.jsonl"
    corr = load("corroborations.jsonl") if corr_path.exists() else []
    run(db, "UNWIND $rows AS r MATCH (n:Narrator {id: r.narrator}), (h:Hadith {id: r.hadith}) "
            "CREATE (n)-[:CORROBORATES {converges_on: r.converges_on, kind: r.kind, on_route: r.on_route}]->(h)",
        corr, "CORROBORATES")

    # aggregated teacher -> student links with evidence and chronology ----
    # "stated" = reports where this pair appears side by side in the chain's
    # own text (not reconstructed, not inherited from another record)
    agg = defaultdict(lambda: {"versions": set(), "collections": set(), "stated": set()})
    for h in to_narr:
        if h["inherited"] or h["via"] == "source":
            continue  # copied from another record: counted where it is stated
        a = agg[(h["teacher"], h["student"])]
        a["versions"].add(h["hadith"])
        a["collections"].add(h["c"])
        if not (h["reconstructed"] or h["inherited"]):
            a["stated"].add(h["hadith"])
    nar = {n["id"]: n for n in narrator_rows}
    taught, levels, chrono = [], Counter(), Counter()
    for (t, s), a in agg.items():
        ta, sa = ar.get(nar[t]["ar_id"]), ar.get(nar[s]["ar_id"])
        attested = bool(ta and sa and (ta["ar_id"] in sa["teachers"] or sa["ar_id"] in ta["students"]))
        level = "attested" if attested else ("recurrent" if len(a["collections"]) >= 2 else "recorded")
        status, gap = chronology(nar[t], nar[s], stated=bool(a["stated"]))
        levels[level] += 1
        chrono[status] += 1
        taught.append({"t": t, "s": s, "versions": len(a["versions"]), "collections": sorted(a["collections"]),
                       "n_collections": len(a["collections"]), "attested": attested, "evidence": level,
                       "chronology": status, "gap_years": gap, "reconstructed_only": not a["stated"],
                       "stated_versions": len(a["stated"])})
    run(db, "UNWIND $rows AS r MATCH (t:Narrator {id: r.t}), (s:Narrator {id: r.s}) "
            "CREATE (t)-[:TAUGHT {versions: r.versions, collections: r.collections, n_collections: r.n_collections, "
            "attested: r.attested, evidence: r.evidence, chronology: r.chronology, gap_years: r.gap_years, "
            "reconstructed_only: r.reconstructed_only, stated_versions: r.stated_versions}]->(s)", taught,
        "TAUGHT (aggregated)")

    # search indexes ---------------------------------------------------------
    for stmt in [
        "CREATE FULLTEXT INDEX matn_ar FOR (h:Hadith) ON EACH [h.matn_fold]",
        "CREATE FULLTEXT INDEX text_en FOR (h:Hadith) ON EACH [h.text_en]",
        "CREATE FULLTEXT INDEX narrator_names FOR (n:Narrator) ON EACH [n.name_en, n.name_fold]",
    ]:
        db.execute(stmt)

    nodes = list(db.execute("MATCH (n) RETURN count(n) AS c"))[0]["c"]
    rels = list(db.execute("MATCH ()-[r]->() RETURN count(r) AS c"))[0]["c"]
    print(f"graph: {nodes:,} nodes, {rels:,} relationships")
    db.close()
    size = STORE.stat().st_size if STORE.is_file() else sum(p.stat().st_size for p in STORE.rglob("*"))
    print(f"evidence levels: {dict(levels)}")
    print(f"chronology: {dict(chrono)}")
    print(f"done in {time.time() - t0:.1f}s -> {STORE} ({size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
