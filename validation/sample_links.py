"""Draw the stratified, seeded sample of narrator links reviewed in
docs/VALIDATION.md: 50 high-confidence and 50 medium-confidence links.

    python validation/sample_links.py > validation/narrator_links_sample.tsv
"""

import json
import random
import sys
from pathlib import Path

DERIVED = Path(__file__).resolve().parents[1] / "data" / "derived"
load = lambda f: [json.loads(l) for l in (DERIVED / f).open(encoding="utf-8")]

links = load("narrator_links.jsonl")
sh = {n["id"]: n for n in load("narrators_sh.jsonl")}
ar = {n["ar_id"]: n for n in load("narrators_ar.jsonl")}

rng = random.Random(2026)
sample = []
for conf in ("high", "medium"):
    pool = [l for l in links if l["confidence"] == conf]
    sample += rng.sample(pool, 50)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
print("\t".join(["n", "confidence", "sh_id", "sh_name", "sh_gen", "sh_died", "sh_places",
                 "ar_id", "ar_name", "ar_tabaqa", "ar_died", "ar_places", "evidence"]))
for i, l in enumerate(sample, 1):
    s, a = sh[l["sh_id"]], ar[l["ar_id"]]
    print("\t".join(str(x) for x in [
        i, l["confidence"], s["id"], s["popular_name"] or s["name_ar"], s["generation"], s["death_year"],
        s["residence"] or "", a["ar_id"], " ".join((a["name"] or "").split()[:7]), a["tabaqa"],
        a["death_year"], "،".join(a["lived"][:2]), ",".join(sorted(l["evidence"])),
    ]))
