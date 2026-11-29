"""Step 5: turn each report's isnad into transmission routes, read from the
Arabic text itself.

SemanticHadith records one flat sequence of narrator ids per report: every
narrator it tagged in the text, in text order, matn and the compiler's notes
included. A flat sequence invents hops: co-narrators ("Zuhayr and Abu
Ghassan told us") become teacher and student, a ح route is glued onto the
end of the previous one, and "Salih, Yunus and Ma'mar also narrated it from
al-Zuhri", said after the matn, becomes a chain to al-Bukhari.

pipeline/isnad_parse.py aligns each sequence position to its name in the
Arabic and reads the connectors between names (see that module). This step
writes the result:

  data/derived/hops.jsonl            one row per hop of every route
  data/derived/corroborations.jsonl  narrators named after the isnad ends

hops.jsonl rows:
  hadith, route, pos, teacher, student   (student COMPILER:XX on the last hop)
  reconstructed  the hop is not stated by this report's text (a ح route the
                 text never joins, attached by the dictionaries' teacher lists
                 or by generation; or an inherited upper part)
  kind           "heard", or "muallaq" on a last hop the compiler did not
                 hear (Bukhari's "wa qala fulan"); draw it dashed
  inherited      the hop comes from the earlier report a "bi-hadha al-isnad"
                 report points back to
  partial        the route stops below the Companion because the report says
                 "with this isnad" and the earlier isnad could not be found
  via            text | story | speaker | convergence | attested | generation |
                 inherited | source | corrected  (how the hop was read; see
                 isnad_parse.py; corrected = read by hand from the Arabic,
                 data/references/chain_corrections.json)
  inherited_from the report an inherited hop was copied from (else null)

Every route is a simple path from its own root to the compiler, stored
complete under its own route id, so a query that follows one route id walks
exactly one route.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import isnad_parse as P  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
LOOKBACK = 5        # bi-hadha al-isnad: how many earlier reports of the chapter to search
MAX_ROUTES = 256    # per report; Muslim's longest tahwil isnads stay well below this
MAX_PREFIXES = 8    # inherited upper parts per partial route


CORRECTIONS_FILE = ROOT / "data" / "references" / "chain_corrections.json"


def load_corrections() -> dict:
    if not CORRECTIONS_FILE.exists():
        return {}
    data = json.loads(CORRECTIONS_FILE.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def corrected(hid: str, fix: dict) -> list[dict]:
    """A report's routes as read by hand from its Arabic (top narrator first)."""
    out = []
    for r in fix["routes"]:
        full = r["path"] + [P.COMPILER]
        hops = [{"teacher": t, "student": s, "via": "corrected", "reconstructed": False, "inherited": False,
                 "kind": "muallaq" if s == P.COMPILER and r.get("muallaq") else "heard"}
                for t, s in zip(full, full[1:])]
        out.append({"path": r["path"], "hops": hops, "partial": bool(r.get("partial")), "report": hid})
    return out


def load(name):
    with (DERIVED / name).open(encoding="utf-8") as f:
        return [json.loads(l) for l in f]


class Attestation:
    """Is narrator `t` listed as a teacher of narrator `s` (or `s` as a
    student of `t`) in the biographical dictionary?"""

    def __init__(self, links, ar_rows):
        self.ar_of = {l["sh_id"]: l["ar_id"] for l in links if l["ar_id"] is not None}
        self.teachers = {r["ar_id"]: set(r["teachers"]) for r in ar_rows}
        self.students = {r["ar_id"]: set(r["students"]) for r in ar_rows}

    def __call__(self, teacher: str, student: str) -> bool:
        a, b = self.ar_of.get(teacher), self.ar_of.get(student)
        if a is None or b is None:
            return False
        return a in self.teachers.get(b, ()) or b in self.students.get(a, ())


def latest_deaths(narrators, links, ar_rows) -> dict[str, int]:
    """Latest death year any recorded opinion allows, as the store's
    coalesce(death_max, death_year): SemanticHadith's year and AR-Sanad's
    death_min / death_max, else AR-Sanad's chosen year."""
    ar = {r["ar_id"]: r for r in ar_rows}
    ar_of = {l["sh_id"]: l["ar_id"] for l in links if l.get("ar_id") is not None}
    out = {}
    for i, n in narrators.items():
        a = ar.get(ar_of.get(i)) or {}
        vals = [v for v in (n.get("death_year"), a.get("death_min"), a.get("death_max")) if v is not None]
        d = max(vals) if vals else a.get("death_year")
        if d is not None:
            out[i] = d
    return out


def build_context(narrators, links, ar_rows) -> P.Context:
    ar = {r["ar_id"]: r for r in ar_rows}
    ar_of = {l["sh_id"]: l["ar_id"] for l in links if l["ar_id"] is not None}
    forms = {i: P.name_forms(n, [ar[ar_of[i]]] if ar_of.get(i) in ar else []) for i, n in narrators.items()}
    return P.Context(narrators, forms, Attestation(links, ar_rows), latest_deaths(narrators, links, ar_rows))


def report_routes(res: P.Parsed, ctx: P.Context) -> list[dict]:
    """Routes of one parsed report as {path, hops: [(t, s, attrs)]}."""
    out = []
    dangling = set(res.dangling)
    for path in P.routes_of(res, MAX_ROUTES):
        root = path[0]
        g = ctx.gen(root)
        partial = res.headless or root in dangling or (res.partial and g != 1 and root not in ctx.mubham)
        hops = []
        full = path + [P.COMPILER]
        for t, s in zip(full, full[1:]):
            h = res.hops[(t, s)]
            hops.append({"teacher": t, "student": s, "via": h.via, "kind": h.kind,
                         "reconstructed": h.reconstructed, "inherited": False})
        out.append({"path": path, "hops": hops, "partial": partial, "report": res.hid})
    return out


def inherit(routes: list[dict], earlier: list[list[dict]], ctx: P.Context) -> list[dict]:
    """Give each partial route the upper part of the nearest earlier report
    (same chapter) that names its root, when that report states one."""
    out = []
    for r in routes:
        if not r["partial"]:
            out.append(r)
            continue
        x = r["path"][0]
        prefixes: list[list[dict]] = []
        for prev in earlier:  # nearest first
            seen = set()
            for pr in prev:
                if x in pr["path"][1:]:
                    i = pr["path"].index(x)
                    key = tuple(pr["path"][:i])
                    if key not in seen:
                        seen.add(key)
                        prefixes.append(pr)
            if prefixes:
                break
        made = []
        for pr in prefixes[:MAX_PREFIXES]:
            i = pr["path"].index(x)
            upper = [dict(h, reconstructed=True, inherited=True, via="inherited",
                          inherited_from=h.get("inherited_from") or pr["report"]) for h in pr["hops"][:i]]
            path = pr["path"][:i] + r["path"]
            if len(set(path)) != len(path):
                continue
            made.append({"path": path, "hops": upper + r["hops"], "report": r["report"],
                         "partial": pr["partial"] or (ctx.gen(path[0]) != 1 and path[0] not in ctx.mubham)})
        out.extend(made or [r])
    return out


def main() -> int:
    hadith = load("hadith.jsonl")
    chains = defaultdict(list)
    for r in load("chains.jsonl"):
        chains[r["hadith"]].append((r["pos"], r["narrator"]))
    narrators = {n["id"]: n for n in load("narrators_sh.jsonl")}
    ctx = build_context(narrators, load("narrator_links.jsonl"), load("narrators_ar.jsonl"))

    # matn.jsonl names, for most bi-hadha al-isnad reports, the earlier report
    # they point back to (checked there to contain the convergence narrator);
    # it is tried first, then the nearest earlier reports of the chapter
    refers_to = {}
    if (DERIVED / "matn.jsonl").exists():
        refers_to = {m["id"]: m["refers_to"] for m in load("matn.jsonl") if m.get("refers_to")}

    fixes = load_corrections()
    stats = Counter()
    order = sorted(hadith, key=lambda h: (h["collection"], h["seq"]))
    recent: dict[str, list[list[dict]]] = defaultdict(list)  # chapter -> routes of its latest reports
    done: dict[str, list[dict]] = {}                          # report -> its routes
    hop_out = (DERIVED / "hops.jsonl").open("w", encoding="utf-8")
    cor_out = (DERIVED / "corroborations.jsonl").open("w", encoding="utf-8")
    for h in order:
        hid = h["id"]
        seq = [x for _, x in sorted(chains.get(hid, []))]
        if hid in fixes and fixes[hid].get("retag"):
            # the source tagged a namesake: read the chain with the person the
            # text names (data/references/chain_corrections.json)
            seq = [fixes[hid]["retag"].get(x, x) for x in seq]
            stats["retagged by hand"] += 1
        if not seq:
            stats["no chain"] += 1
            continue
        res = P.parse_report(hid, h["text_ar"], seq[::-1], ctx)
        routes = report_routes(res, ctx)
        fix = fixes.get(hid) if hid in fixes and fixes[hid].get("routes") else None
        if fix and fix.get("inherit"):
            # a hand-read "with this isnad" record: its partial routes still
            # take the upper chain of the record they point back to
            routes = corrected(hid, fix)
        if any(r["partial"] for r in routes):
            stats["partial before inheritance"] += 1
            earlier = list(reversed(recent[h["chapter"]]))
            if refers_to.get(hid) in done:
                earlier = [done[refers_to[hid]]] + earlier
            routes = inherit(routes, earlier, ctx)
            if not any(r["partial"] for r in routes):
                stats["completed by inheritance"] += 1
        corroborations = res.corroborations
        if fix:
            # read by hand from the Arabic: these routes replace the parser's,
            # after inheritance, so nothing is added to them (unless the entry
            # asks to inherit, above)
            if not fix.get("inherit"):
                routes = corrected(hid, fix)
            on = {n for r in routes for n in r["path"]}
            corroborations = [c for c in corroborations if c["narrator"] not in on] + [
                {"hadith": hid, "note": 0, "on_route": False, **c} for c in fixes[hid].get("corroborations", [])]
            stats["corrected by hand"] += 1
        if not routes:
            # nothing in the text could be read as an isnad: keep the source's
            # sequence, flagged as reconstructed
            stats["source fallback"] += 1
            path = seq
            path = [x for i, x in enumerate(path) if x not in path[:i]]
            full = path + [P.COMPILER]
            routes = [{"path": path, "partial": False, "report": hid,
                       "hops": [{"teacher": t, "student": s, "via": "source", "kind": "heard",
                                 "reconstructed": True, "inherited": False} for t, s in zip(full, full[1:])]}]
        recent[h["chapter"]].append(routes)
        recent[h["chapter"]] = recent[h["chapter"]][-LOOKBACK:]
        done[hid] = routes
        stats["reports"] += 1
        stats["routes"] += len(routes)
        stats["multi-route reports"] += len(routes) > 1
        stats["restored narrators"] += sum(1 for m in res.mentions if m.restored)
        stats["corroborations"] += len(corroborations)
        stats["muallaq routes"] += sum(1 for r in routes if r["hops"][-1]["kind"] == "muallaq")
        stats["partial routes"] += sum(1 for r in routes if r["partial"])
        stats["reconstructed routes"] += sum(1 for r in routes if any(x["reconstructed"] for x in r["hops"]))
        comp = "COMPILER:" + h["collection"]
        for k, r in enumerate(routes):
            for i, x in enumerate(r["hops"]):
                hop_out.write(json.dumps({
                    "hadith": hid, "route": k, "pos": i, "teacher": x["teacher"],
                    "student": comp if x["student"] == P.COMPILER else x["student"],
                    "reconstructed": x["reconstructed"], "kind": x["kind"], "inherited": x["inherited"],
                    "partial": r["partial"], "via": x["via"],
                    "inherited_from": x.get("inherited_from")}) + "\n")
        for c in corroborations:
            cor_out.write(json.dumps(c, ensure_ascii=False) + "\n")
    hop_out.close()
    cor_out.close()
    print("routes: " + ", ".join(f"{k} {v:,}" for k, v in stats.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
