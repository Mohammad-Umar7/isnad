"""Fetch the two public source datasets into data/raw/.

Sources (see DATA_LICENSES.md for licences and citations):

* SemanticHadith KG v2 (Kamran et al.): 34,457 hadith from the six canonical
  collections, each with a resolved narrator chain, plus 6,786 narrator records.
* AR-Sanad narrator data (Somaia et al.): ~18K narrators with Ibn Hajar's and
  al-Dhahabi's reliability grades, dates, cities and teacher/student lists.

Run:  python pipeline/download.py
"""

from __future__ import annotations

import hashlib
import sys
import urllib.request
import zipfile
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"

SOURCES = {
    "SemanticHadithKGV2.ttl.zip": (
        "https://github.com/A-Kamran/SemanticHadith-V2/raw/main/SemanticHadithKGV2.ttl.zip",
        None,
    ),
    "ar_sanad_narrators.csv": (
        "https://raw.githubusercontent.com/somaia02/Narrator-Disambiguation/main/Narrators%20data.csv",
        None,
    ),
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(name: str, url: str) -> Path:
    target = RAW / name
    if target.exists() and target.stat().st_size > 0:
        print(f"  have  {name} ({target.stat().st_size:,} bytes)")
        return target
    print(f"  fetch {name}")
    req = urllib.request.Request(url, headers={"User-Agent": "isnad-pipeline/1.0"})
    with urllib.request.urlopen(req) as resp, target.open("wb") as out:
        while chunk := resp.read(1 << 20):
            out.write(chunk)
    print(f"        {target.stat().st_size:,} bytes  sha256={sha256(target)[:16]}...")
    return target


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    print(f"Downloading sources into {RAW}")
    for name, (url, _digest) in SOURCES.items():
        fetch(name, url)

    ttl = RAW / "SemanticHadithKGV2.ttl"
    if not ttl.exists():
        print("  unzip SemanticHadithKGV2.ttl.zip")
        with zipfile.ZipFile(RAW / "SemanticHadithKGV2.ttl.zip") as z:
            z.extract("SemanticHadithKGV2.ttl", RAW)
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
