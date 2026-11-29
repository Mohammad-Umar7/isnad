"""`isnad` command line.

    isnad stats
    isnad trace "bukhari 1"
    isnad breadth "bukhari 1"
    isnad surgery "bukhari 1" --remove "Yahya ibn Sa'id al-Ansari"
    isnad depends "Abu Hurayra"
    isnad narrator "Malik ibn Anas"
    isnad verify "The reward of deeds depends upon the intentions ..."
    isnad flags            chronology problems in the recorded links
    isnad critics          narrators the two critics grade far apart
    isnad queries          list the Cypher query pack
    isnad cypher "MATCH (n:Narrator) RETURN count(n)"

Add --json to any command for machine-readable output.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from . import analysis as A
from .store import query_names, query_params, query_text, shared
from .verify import ALTERED, NOT_FOUND, VERIFIED, verify

_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def c(text, code):
    return f"\033[{code}m{text}\033[0m" if _COLOR else str(text)


def bold(t):
    return c(t, "1")


def dim(t):
    return c(t, "2")


def green(t):
    return c(t, "32")


def red(t):
    return c(t, "31")


def gold(t):
    return c(t, "33")


EVIDENCE_MARK = {"attested": green("attested"), "recurrent": gold("recurrent"), "recorded": dim("recorded"),
                 "compiler": dim("compiler")}
CHRONO_MARK = {"ok": "", "unknown": dim("dates unknown"), "tight": gold("tight dates"),
               "implausible": red("implausible dates"), "impossible": red("IMPOSSIBLE dates")}


def narrator_line(n: dict) -> str:
    if n["id"].startswith("COMPILER:"):
        return bold(n.get("name") or n["id"]) + dim("  (compiler)")
    bits = [bold(n.get("name") or "?")]
    if n.get("name_ar"):
        bits.append(dim(n["name_ar"]))
    meta = []
    if n.get("generation"):
        meta.append(f"gen {n['generation']}")
    if n.get("died"):
        meta.append(f"d. {n['died']} AH")
    if n.get("grade"):
        meta.append(f"Ibn Hajar: {n['grade']}")
    if meta:
        bits.append(dim("· " + " · ".join(meta)))
    return "  ".join(bits)


def cmd_stats(args):
    s = A.stats()
    if args.json:
        return s
    print(bold("ISNAD store") + dim(f"  {shared().path}"))
    print(f"  {s['reports']:,} reports · {s['narrators']:,} narrators · {s['families']:,} report families")
    print(f"  {s['hops']:,} transmission hops · {s['links']:,} teacher→student links, "
          f"{s['attested_links']:,} attested in the biographical dictionaries")


def cmd_trace(args):
    t = A.trace(args.report)
    if args.json:
        return t
    r = t["report"]
    print(bold(r["label"]) + dim(f"  {r['id']} · {r['routes']} route(s)" + (" · reconstructed from a tahwil" if r["reconstructed"] else "")))
    if r.get("text_en"):
        print("  " + r["text_en"][:300] + ("…" if len(r["text_en"]) > 300 else ""))
    for route in t["routes"]:
        print()
        print(bold(f"Route {route['route'] + 1}") + dim("  (root first: who heard from whom)"))
        for i, n in enumerate(route["narrators"]):
            print(("  " if i == 0 else "  ") + narrator_line(n))
            if i < len(route["hops"]):
                h = route["hops"][i]
                marks = [EVIDENCE_MARK.get(h["evidence"], h["evidence"] or "")]
                if h.get("chronology") and CHRONO_MARK.get(h["chronology"]):
                    marks.append(CHRONO_MARK[h["chronology"]])
                print("     │ " + "  ".join(m for m in marks if m))
        w = route["weakest"]
        if w:
            print(dim(f"  weakest graded narrator: {w['name']} — rank {w['rank']} ({w['label']}), {w['ungraded']} ungraded"))


def cmd_breadth(args):
    b = A.breadth(args.report)
    if args.json:
        return b
    print(bold(b["report"]["label"]) + dim(f"  family {b['family']} · {len(b['versions'])} versions in "
                                          f"{', '.join(b['collections'])}"))
    width = max((l["breadth"] for l in b["layers"]), default=1)
    for l in b["layers"]:
        bar = "█" * l["breadth"]
        tag = "" if l.get("covers_all", True) else dim(f"  ({l['versions']}/{l['total']} versions)")
        names = ", ".join(l["narrators"][:4]) + (" …" if len(l["narrators"]) > 4 else "")
        print(f"  gen {str(l['generation'] or '?'):>2}  {gold(bar):<{width}}  {l['breadth']:>2}  {dim(names)}{tag}")
    print()
    print(bold(f"Profile: {b['profile']}") + "  " + b["note"])
    if b["pivots"]:
        print(dim("Pivots (every version passes through): ") + ", ".join(p["name"] for p in b["pivots"]))


def cmd_surgery(args):
    s = A.surgery(args.report, args.remove)
    if args.json:
        return s
    print(bold(f"Remove {s['removed']['name']}") + dim(f"  from the transmission of {s['report']['label']}"))
    for v in s["versions"]:
        mark = green("survives") if v["survives"] else red("loses every route")
        print(f"  {v['label']:<28} {v['surviving_routes']}/{v['routes']} routes  {mark}")
    print()
    print(bold(f"{s['surviving']} of {s['total']} versions keep a complete route") +
          dim(f"  (routes {s['routes_before']} → {s['routes_after']})"))


def cmd_depends(args):
    d = A.dependence(args.narrator)
    if args.json:
        return d
    print(bold(d["narrator"]["name"]) + dim(f"  {d['narrator']['name_ar'] or ''}"))
    print(f"  appears on a complete route of {d['touched']:,} reports")
    print(f"  {red(format(d['sole_dependence'], ','))} of them rest on this narrator alone (every route passes through)")
    print(f"  {green(format(d['survive_by_other_routes'], ','))} survive through other routes")


def cmd_narrator(args):
    n = A.narrator(args.name)
    if args.json:
        return n
    p = n["narrator"]
    print(narrator_line(p))
    for g in n["grades"]:
        print(f"  {g['critic']} ({g['work']}): {g['grade']}" + dim(f"  → rank {g['rank']} {g['label'] or ''}"))
    if n["places"]:
        print(dim("  places: ") + ", ".join(sorted({f"{x['city']}" for x in n["places"]})))
    print(f"  {n['teacher_count']} teachers · {n['student_count']} students in the chains · on {p['versions']} reports")
    if n["top_teachers"]:
        print(dim("  heard most from: ") + ", ".join(f"{t['name']} ({t['versions']})" for t in n["top_teachers"][:5]))
    if n["top_students"]:
        print(dim("  taught most: ") + ", ".join(f"{t['name']} ({t['versions']})" for t in n["top_students"][:5]))


def cmd_verify(args):
    text = args.text if args.text != "-" else sys.stdin.read()
    r = verify(text)
    if args.json:
        return r
    colour = {VERIFIED: green, ALTERED: gold, NOT_FOUND: red}[r["verdict"]]
    print(colour(bold(r["verdict"].replace("_", " "))) + "  " + r["reason"])
    m = r.get("match")
    if m:
        print()
        print(bold(m["label"]) + dim(f"  {m['id']} · {m.get('versions') or 1} version(s) in "
                                     f"{', '.join(m.get('collections') or [m['id'][:2]])}"))
        print("  stored text: " + m["stored_text"][:400])
        if m.get("chain"):
            print(dim("  chain: ") + " → ".join(m["chain"]))
    for d in r.get("diff") or []:
        if d["op"] == "added":
            print(red(f"  + added:   {d['quote']}"))
        elif d["op"] == "dropped":
            print(gold(f"  - dropped: {d['source']}"))
        elif d["op"] == "changed":
            print(gold(f"  ~ changed: {d['source']}  →  {d['quote']}"))
    if r.get("closest"):
        print(dim(f"  closest stored report: {r['closest']['label']} — quote its stored text:"))
        print("  " + r["closest"]["stored_text"][:400])


def cmd_flags(args):
    rows = A.chronology_flags(args.limit)
    if args.json:
        return rows
    print(bold("Links the recorded dates cannot support") + dim("  (gap in the chain, dating error, or mis-identified narrator)"))
    for r in rows:
        born = f", born {r['student_born']}" if r.get("student_born") else ""
        print(f"  {r['teacher_name']} (d. {r['teacher_died']}) → {r['student_name']} (d. {r['student_died']}{born})  "
              + red(r["chronology"]) + dim(f"  {r['versions']} report(s), {r['evidence']}"))


def cmd_critics(args):
    rows = A.critics_disagree(args.limit)
    if args.json:
        return rows
    print(bold("Ibn Hajar and al-Dhahabi disagree by two or more ranks"))
    for r in rows:
        print(f"  {r['name']}  " + dim(f"({r['versions']} reports)"))
        print(f"     Ibn Hajar {r['ibn_hajar_rank']}: {r['ibn_hajar']}   |   al-Dhahabi {r['dhahabi_rank']}: {r['dhahabi']}")


def cmd_queries(args):
    rows = [{"name": n, "params": query_params(n)} for n in query_names()]
    if args.json:
        return rows
    for r in rows:
        head = query_text(r["name"]).splitlines()[0].lstrip("/ ")
        print(f"  {bold(r['name']):<32} {dim(', '.join('$' + p for p in r['params']))}")
        print(f"      {dim(head)}")


def cmd_cypher(args):
    params = json.loads(args.params) if args.params else {}
    rows = shared().run(args.query, **params)
    return rows if args.json else print(json.dumps(rows, ensure_ascii=False, indent=2, default=str))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="isnad", description="Transmission Integrity Engine on Relate.")
    p.add_argument("--json", action="store_true", help="print JSON instead of text")
    p.add_argument("--store", help="path to the Relate store (default: data/isnad or $ISNAD_STORE)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("stats", help="what is in the store").set_defaults(fn=cmd_stats)
    s = sub.add_parser("trace", help="every route of a report, hop by hop")
    s.add_argument("report", help="e.g. 'bukhari 1', 'muslim 1907a', 'SB-HD0001'")
    s.set_defaults(fn=cmd_trace)
    s = sub.add_parser("breadth", help="transmission breadth per generation across all versions")
    s.add_argument("report")
    s.set_defaults(fn=cmd_breadth)
    s = sub.add_parser("surgery", help="remove a narrator: which versions keep a route?")
    s.add_argument("report")
    s.add_argument("--remove", required=True, help="narrator name or id")
    s.set_defaults(fn=cmd_surgery)
    s = sub.add_parser("depends", help="corpus-wide: reports resting on one narrator alone")
    s.add_argument("narrator")
    s.set_defaults(fn=cmd_depends)
    s = sub.add_parser("narrator", help="grades, places, teachers and students")
    s.add_argument("name")
    s.set_defaults(fn=cmd_narrator)
    s = sub.add_parser("verify", help="may this quotation be presented as a sourced report?")
    s.add_argument("text", help="the quotation, or - to read stdin")
    s.set_defaults(fn=cmd_verify)
    s = sub.add_parser("flags", help="links the recorded dates cannot support")
    s.add_argument("--limit", type=int, default=15)
    s.set_defaults(fn=cmd_flags)
    s = sub.add_parser("critics", help="narrators the two critics grade far apart")
    s.add_argument("--limit", type=int, default=15)
    s.set_defaults(fn=cmd_critics)
    sub.add_parser("queries", help="list the Cypher query pack").set_defaults(fn=cmd_queries)
    s = sub.add_parser("cypher", help="run any read-only Cypher against the store")
    s.add_argument("query")
    s.add_argument("--params", help="JSON object of parameters")
    s.set_defaults(fn=cmd_cypher)
    return p


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    if args.store:
        os.environ["ISNAD_STORE"] = args.store
    try:
        out = args.fn(args)
    except LookupError as e:
        print(red(str(e)), file=sys.stderr)
        return 2
    if args.json and out is not None:
        print(json.dumps(out, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
