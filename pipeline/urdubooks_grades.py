"""Step 4d: al-Albani's and Hafiz Zubair Ali Za'i's grades for the four Sunan.

Our reports come from islamicurdubooks.com (SemanticHadith took them from
there, numbering and all), and every hadith page of the four Sunan there
ends with two lines:

  قال الشيخ الألباني: صحيح
  قال الشيخ زبير على زئي: ضعيف / إسناده ضعيف / <his reasons> / <his book, page>

Because the page *is* the source of our record (same book id, same number,
`url` in hadith.jsonl), each grade attaches to its report with no text
matching. The script keeps only those two lines, verbatim, never the page's
text or translation:

  crawl   python pipeline/urdubooks_grades.py crawl
          polite (4 requests at a time, a pause after each), resumable: lines
          already in data/raw/urdubooks/grades.jsonl are skipped
  build   python pipeline/urdubooks_grades.py build
          writes data/references/urdubooks_grades.tsv
            id  by  grade  detail  class
          by      albani | zubair_ali_zai
          grade   the verdict as written (Za'i's first line; al-Albani's
                  first clause, before his book references)
          detail  the rest as written (Za'i's reasons and source, al-Albani's
                  references), at most 400 characters
          class   sahih | hasan | daif | mawdu | mixed | other, from the
                  verdict's first word, for colour only

Al-Bukhari and Muslim carry no such lines. Run with system Python (the
.venv's OpenSSL cannot fetch HTTPS on this machine).
"""

from __future__ import annotations

import html
import json
import re
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
CACHE = ROOT / "data" / "raw" / "urdubooks" / "grades.jsonl"
OUT = ROOT / "data" / "references" / "urdubooks_grades.tsv"
BOOKS = ("SD", "JT", "SN", "IM")
WORKERS, PAUSE = 4, 0.5

_LINE = {
    "albani": re.compile(r"قال الشيخ الألباني:\s*<span class=\"hukm_detail_color\">(.*?)</span>", re.S),
    "zubair_ali_zai": re.compile(r"قال الشيخ زبير على زئي:\s*<span class=\"hukm_detail_color\">(.*?)</span>", re.S),
}
_TITLE = re.compile(r"<title>\s*حدیث نمبر\s*(\d+)")


def text_lines(fragment: str) -> list[str]:
    s = re.sub(r"<br\s*/?>", "\n", fragment)
    s = html.unescape(re.sub(r"<[^>]+>", "", s))
    return [re.sub(r"\s+", " ", l).strip() for l in s.split("\n") if l.strip()]


def fetch(url: str) -> str:
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            return urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
        except Exception as e:  # network hiccup or a busy server: back off
            if attempt == 3:
                raise
            time.sleep(10 * (attempt + 1))
    return ""


def crawl() -> int:
    hadith = [json.loads(l) for l in (DERIVED / "hadith.jsonl").open(encoding="utf-8")]
    todo = [h for h in hadith if h["collection"] in BOOKS]
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if CACHE.exists():
        done = {json.loads(l)["id"] for l in CACHE.open(encoding="utf-8") if l.strip()}
    todo = [h for h in todo if h["id"] not in done]
    print(f"{len(done)} pages cached, {len(todo)} to fetch", flush=True)
    lock = threading.Lock()
    count = [0]

    def one(h: dict) -> None:
        try:
            page = fetch(h["url"])
            m = _TITLE.search(page)
            row = {"id": h["id"], "number": h["ref"], "page_number": m.group(1) if m else None,
                   **{k: text_lines(r.group(1)) if (r := rx.search(page)) else None for k, rx in _LINE.items()}}
        except Exception as e:
            row = {"id": h["id"], "number": h["ref"], "error": str(e)[:200]}
        with lock:
            with CACHE.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            count[0] += 1
            if count[0] % 200 == 0:
                print(f"{count[0]} / {len(todo)}", flush=True)
        time.sleep(PAUSE)

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(one, todo))
    print("crawl done", flush=True)
    return 0


# Urdu / Persian letter forms in some verdicts («ضعیف», «إسنادہ»): read as Arabic
_LETTERS = str.maketrans({"ی": "ي", "ہ": "ه", "ک": "ك", "ﷲ": "الله", "ۃ": "ة"})
_GRADE_WORDS = ("صحيح", "حسن", "ضعيف", "موضوع", "منكر", "شاذ", "مرسل", "منقطع", "مضطرب", "مقطوع", "موقوف",
                "باطل", "بخاري", "البخاري", "مسلم", "متفق", "اسناد", "إسناد", "سند")


def is_grade(g: str) -> bool:
    """A verdict, not a placeholder («**»), a note that there is none
    («سكت عنه الشيخ») or a stray reference line."""
    t = g.translate(_LETTERS)
    if re.fullmatch(r"[\s*]*", t) or "albanistatus" in t or "سكت عنه" in t:
        return False
    return any(w in t for w in _GRADE_WORDS)


def grade_class(g: str) -> str:
    """Colour only, from the verdict's first word; the words are shown as written."""
    t = re.sub(r"[ً-ْٰ]", "", g.translate(_LETTERS)).strip()
    t = re.sub(r"^\([^)]*\)\s*", "", t)          # «(حديث عائشة) صحيح»
    t = re.sub(r"^(حديث|هذا)\s+", "", t)           # «حديث صحيح»
    if re.match(r"^(1|١)\s*[:-]", t):
        return "mixed"
    t = re.sub(r"^(اسناده|إسناده|سنده)\s+", "", t)
    first = t.split()[0] if t.split() else ""
    first = first.strip("،,.:")
    if first.startswith("صحيح"):
        return "sahih"
    if first.startswith("حسن"):
        return "hasan"
    if first.startswith(("ضعيف", "منكر", "شاذ", "مرسل", "منقطع", "مضطرب")):
        return "daif"
    if first.startswith(("بخاري", "البخاري", "متفق")):
        return "sahih"  # "in al-Bukhari (and Muslim)"
    if first.startswith(("موضوع", "باطل", "كذب")):
        return "mawdu"
    return "other"


def split_verdict(by: str, lines: list[str]) -> tuple[str, str]:
    """(verdict, detail). Za'i: first line, then his reasons and source.
    al-Albani: the clause before his book references ("صحيح، صحيح أبي داود (11)")."""
    if by == "zubair_ali_zai":
        verdict, rest = lines[0], " / ".join(lines[1:])
    else:
        # the verdict runs to the first comma after which only his book
        # references follow ("صحيح، ابن ماجة (272)", "صحيح، صحيح أبي داود (11)")
        full = " ".join(lines)
        verdict, rest = full, ""
        for m in re.finditer(r"\s*[،,]\s*", full):
            tail = full[m.end():]
            if re.search(r"\(\s*\d", tail):
                verdict, rest = full[:m.start()], tail
                break
    if len(rest) > 400:
        rest = rest[:400].rsplit(" ", 1)[0] + " …"
    return verdict.strip(" ،,"), rest


def build() -> int:
    rows = [json.loads(l) for l in CACHE.open(encoding="utf-8") if l.strip()]
    latest = {r["id"]: r for r in rows}  # a re-fetched page replaces an error
    out = ["id\tby\tgrade\tdetail\tclass"]
    errors = mismatched = skipped = 0
    for hid in sorted(latest):
        r = latest[hid]
        if r.get("error"):
            errors += 1
            continue
        if r.get("page_number") and r["page_number"] != str(int(r["number"])):
            mismatched += 1  # the page is not the record it should be: keep nothing
            continue
        for by in ("albani", "zubair_ali_zai"):
            lines = r.get(by)
            if not lines:
                continue
            verdict, detail = split_verdict(by, lines)
            if not verdict or not is_grade(verdict):
                skipped += 1
                continue
            clean = lambda s: s.replace("\t", " ").replace("\n", " ")
            out.append(f"{hid}\t{by}\t{clean(verdict)}\t{clean(detail)}\t{grade_class(verdict)}")
    OUT.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"{len(latest)} pages · {errors} errors · {mismatched} wrong page · {skipped} lines not a grade · "
          f"{len(out) - 1} grades -> "
          f"{OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    sys.exit(crawl() if cmd == "crawl" else build())
