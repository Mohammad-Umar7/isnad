"""Rebuild the whole graph from the public sources in one command.

    python pipeline/run_all.py

Steps (each is a standalone script you can run on its own):
  download.py              fetch SemanticHadith KG v2 and AR-Sanad narrators
  parse_semantic_hadith.py reports, chains and narrators from the Turtle file
  parse_ar_sanad.py        grades, generations, cities, teacher/student lists
  resolve_narrators.py     link the two narrator tables (attributes + graph)
  families.py              parallel versions of each report across books
  routes.py                transmission hops, re-splitting flattened chains
  build_store.py           write the Relate store data/isnad/
  export_web.py            compact JSON for the in-browser (WASM) explorer

Takes about two minutes on a laptop.
"""

from __future__ import annotations

import runpy
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEPS = [
    "download.py",
    "parse_semantic_hadith.py",
    "parse_ar_sanad.py",
    "resolve_narrators.py",
    "families.py",
    "routes.py",
    "build_store.py",
    "export_web.py",
]


def main() -> int:
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, str(HERE.parent))
    t0 = time.time()
    for step in STEPS:
        path = HERE / step
        if not path.exists():
            print(f"-- skip {step} (not present)")
            continue
        print(f"\n== {step}")
        t = time.time()
        try:
            runpy.run_path(str(path), run_name="__main__")
        except SystemExit as e:
            if e.code not in (0, None):
                print(f"!! {step} failed with exit code {e.code}")
                return int(e.code)
        print(f"   ({time.time() - t:.1f}s)")
    print(f"\nPipeline finished in {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
