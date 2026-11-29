"""Step 4b: cite every report by the number readers can look up.

SemanticHadith takes its reports from islamicurdubooks.com in the Shamela
numbering. For al-Bukhari, Abu Dawud, al-Tirmidhi and Ibn Majah that is the
standard numbering used by sunnah.com and most printed editions. For Sahih
Muslim and Sunan an-Nasa'i it is not: "Sahih Muslim 7292" in Shamela is
"Sahih Muslim 2905a" (Muhammad Fu'ad Abd al-Baqi's numbering) on sunnah.com,
and an-Nasa'i drifts by up to 32 numbers. A reader who looks up a Shamela
number elsewhere finds a different hadith or nothing, which in a tool about
false citations is the one mistake we cannot make.

This script matches every report to its sunnah.com entry by its Arabic text
(the same words in the same order, folded), for all six books, and writes

  data/references/sunnah_com.tsv
    id  cite  label  url  shamela  match  en_match

  cite     the citable number ("2905a", "1")
  label    "Sahih Muslim 2905a"
  shamela  the source's own number, kept for Muslim and an-Nasa'i
  match    word overlap of the Arabic texts (1.0 = same words)
  en_match word overlap of our English text with sunnah.com's (al-Bukhari
           and Abu Dawud, the two books with English in the source)

Only reference numbers are kept from sunnah.com, never its text. The pages
are cached in data/raw/sunnah/ (not committed); the TSV is committed so the
rest of the pipeline runs offline.
"""

from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from isnad.arabic import fold  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
CACHE = ROOT / "data" / "raw" / "sunnah"
OUT = ROOT / "data" / "references" / "sunnah_com.tsv"

SLUG = {"SB": "bukhari", "SM": "muslim", "SD": "abudawud", "JT": "tirmidhi", "SN": "nasai", "IM": "ibnmajah"}
NAME = {"SB": "Sahih al-Bukhari", "SM": "Sahih Muslim", "SD": "Sunan Abi Dawud", "JT": "Jami at-Tirmidhi",
        "SN": "Sunan an-Nasa'i", "IM": "Sunan Ibn Majah"}
SHAMELA_DIFFERS = {"SM", "SN"}
MIN_MATCH = 0.85


def get(url: str, cache: Path) -> str:
    if cache.exists():
        return cache.read_text(encoding="utf-8")
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (isnad reference check)"})
            text = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(text, encoding="utf-8")
            time.sleep(1)
            return text
        except Exception as e:  # network hiccup: back off and retry
            print(f"  retry {url}: {e}")
            time.sleep(8)
    raise RuntimeError(f"could not fetch {url}")


def plain(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def sunnah_entries(code: str) -> list[dict]:
    """Every hadith of one collection on sunnah.com, in book order."""
    slug = SLUG[code]
    index = get(f"https://sunnah.com/{slug}", CACHE / f"{slug}_index.html")
    books = []
    for b in re.findall(rf'href="/{slug}/([a-z0-9]+)"', index):
        if b not in books and b != "about":
            books.append(b)
    rows = []
    for b in books:
        page = get(f"https://sunnah.com/{slug}/{b}", CACHE / f"{slug}_{b}.html")
        for block in page.split('class="actualHadithContainer')[1:]:
            ref = re.search(r'hadith_reference_sticky">(.*?)</div>', block)
            ar = re.search(r'class="arabic_hadith_full arabic">(.*?)</div>', block, re.S)
            en = re.search(r'class="english_hadith_full">(.*?)<div class="arabic_hadith_full', block, re.S)
            # the grade line(s) under the hadith: "Sahih (Al-Albani)"; read by
            # pipeline/sunnah_grades.py, not used for the alignment
            grades = [g for g in (plain(x) for x in re.findall(
                r'<td class=english_grade width="36%">(.*?)</td>', block, re.S)) if g]
            if ref:
                rows.append({"ref": html.unescape(ref.group(1)).strip(), "ar": plain(ar.group(1)) if ar else "",
                             "en": plain(en.group(1)) if en else "", "grades": grades, "page": b})
    return rows


# "وحدثنا", "و حدثنا" (a stray space, on both sites) and "حدثنا" are the same
# word for matching: the conjunction is dropped from the transmission verbs
_VERBS = {"حدثنا", "حدثني", "اخبرنا", "اخبرني", "انبانا", "سمعت", "قال", "قالت", "عن"}


def ar_words(t: str | None) -> set[str]:
    words = (w[1:] if w.startswith("و") and w[1:] in _VERBS else w for w in fold(t).split())
    return {w for w in words if len(w) > 2}


_EN_STOP = set("the and of to in a he was that his is for with i on you it by they be not from had said "
               "allah's apostle messenger prophet ﷺ narrated".split())


def en_words(t: str | None) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", (t or "").lower()) if len(w) > 2 and w not in _EN_STOP}


def overlap(a: set, b: set) -> float:
    return len(a & b) / max(1, min(len(a), len(b))) if a and b else 0.0


def cite_of(code: str, ref: str) -> tuple[str, str, str]:
    """'Sahih Muslim 2905 a' -> ('2905a', 'Sahih Muslim 2905a', url)."""
    num = re.sub(r"^.*?(Introduction\s+)?(\d.*)$", lambda m: (m.group(1) or "") + m.group(2), ref).strip()
    intro = num.startswith("Introduction")
    num = re.sub(r"\s+(?=[a-z])", "", num.replace("Introduction", "").strip())
    first = re.match(r"\d+[a-z]*", num).group()  # Muslim runs to two letters: 715aa, 1211ah
    if intro:
        return f"intro {num}", f"{NAME[code]}, Introduction {num}", f"https://sunnah.com/{SLUG[code]}/introduction"
    return num, f"{NAME[code]} {num}", f"https://sunnah.com/{SLUG[code]}:{first}"


def covers(cite: str, number: str) -> bool:
    """Does a sunnah.com citation ("299, 300", "5709-5712", "1a") include our number?"""
    n = int(number)
    for a, b in re.findall(r"(\d+)[a-z]?(?:\s*-\s*(\d+))?", cite):
        if int(a) == n or (b and int(a) <= n <= int(b)):
            return True
    return False


def align(code: str, ours: list[dict], theirs: list[dict]) -> dict[str, tuple[int, float]]:
    """Map each of our reports to a sunnah.com entry: walk both lists in book
    order with a small look-ahead, then search globally for the leftovers."""
    tw = [ar_words(t["ar"]) for t in theirs]
    out: dict[str, tuple[int, float]] = {}
    j = 0
    for h in ours:
        w = ar_words(h["text_ar"])
        window = range(max(0, j - 3), min(len(theirs), j + 40))
        scores = {k: overlap(w, tw[k]) for k in window}
        best = max(scores.values(), default=0.0)
        if best >= MIN_MATCH:
            # a book can repeat a text a few entries apart (an-Nasa'i gives
            # the same chain twice): of the entries that match about as well,
            # take the next one in order
            bk = min((k for k, s in scores.items() if s >= best - 0.02), key=lambda k: abs(k - j))
            out[h["id"]] = (bk, scores[bk])
            j = bk + 1
    # Leftovers are searched in the whole book. A text can occur there more
    # than once (Muslim repeats short "with this isnad" records; al-Tirmidhi's
    # "wa haddathana Qutayba 'an Malik nahwahu" matches dozens of entries), so
    # among the entries that match about as well, take the one nearest to
    # where the report's neighbours were matched.
    pos = {h["id"]: i for i, h in enumerate(ours)}
    placed = sorted((pos[i], k) for i, (k, _) in out.items())
    def expected(i):
        before = [k for p, k in placed if p < i]
        after = [k for p, k in placed if p > i]
        return before[-1] + 1 if before else (after[0] - 1 if after else 0)
    for h in ours:
        if h["id"] in out:
            continue
        w = ar_words(h["text_ar"])
        scores = [overlap(w, t) for t in tw]
        best = max(scores) if scores else 0.0
        if best < MIN_MATCH:
            continue
        near = expected(pos[h["id"]])
        bk = min((k for k, s in enumerate(scores) if s >= best - 0.02), key=lambda k: abs(k - near))
        out[h["id"]] = (bk, scores[bk])
    if code not in SHAMELA_DIFFERS:
        # These books share the standard numbering, and al-Bukhari repeats
        # reports with near-identical text: when the entry with our own
        # number matches as well as the best one, it is the right one.
        by_num: dict[str, list[int]] = {}
        for k, t in enumerate(theirs):
            for n in re.findall(r"\d+", re.sub(r"^\D+", "", t["ref"])):
                by_num.setdefault(n, []).append(k)
        for h in ours:
            w = ar_words(h["text_ar"])
            best = out.get(h["id"], (None, 0.0))[1]
            for k in by_num.get(h["ref"], []):
                s = overlap(w, tw[k])
                if s >= MIN_MATCH and s >= best - 0.05:
                    out[h["id"]] = (k, s)
                    break
    return out


def main() -> int:
    hadith = [json.loads(l) for l in (DERIVED / "hadith.jsonl").open(encoding="utf-8")]
    lines = ["id\tcite\tlabel\turl\tshamela\tmatch\ten_match"]
    for code in SLUG:
        ours = sorted((h for h in hadith if h["collection"] == code), key=lambda h: int(h["ref"]))
        theirs = sunnah_entries(code)
        found = align(code, ours, theirs)
        labels = Counter(cite_of(code, t["ref"])[0] for t in theirs if re.search(r"\d", t["ref"]))
        same = moved = missing = relabelled = 0
        for h in ours:
            hit = found.get(h["id"])
            if not hit:
                missing += 1
                # no sunnah.com entry carries this text: cite the source's own
                # number, named as such, and link nothing we could not check
                scheme = "Shamela" if code in SHAMELA_DIFFERS else "source"
                lines.append(f"{h['id']}\t\t{NAME[code]}, {scheme} no. {h['ref']}\t\t{h['ref']}\t\t")
                continue
            k, s = hit
            cite, label, url = cite_of(code, theirs[k]["ref"])
            if code not in SHAMELA_DIFFERS and not cite.startswith("intro") and not covers(cite, h["ref"])                     and labels[cite] > 1 and h["ref"] not in labels:
                # sunnah.com prints the same number on two different entries
                # (a typo: its Ibn Majah 1965 is labelled "1955"), and no entry
                # carries ours. These books share the standard numbering, so
                # cite our number and link the chapter page that holds the text.
                cite, label = h["ref"], f"{NAME[code]} {h['ref']}"
                url = f"https://sunnah.com/{SLUG[code]}/{theirs[k]['page']}"
                relabelled += 1
            if code not in SHAMELA_DIFFERS and not covers(cite, h["ref"]):
                moved += 1  # never expected: these books share the standard numbering
            same += cite == h["ref"]
            en = ""
            if h.get("full_en"):
                en = f"{overlap(en_words(h['full_en']), en_words(theirs[k]['en'])):.2f}"
            shamela = h["ref"] if code in SHAMELA_DIFFERS else ""
            lines.append(f"{h['id']}\t{cite}\t{label}\t{url}\t{shamela}\t{s:.2f}\t{en}")
        print(f"{NAME[code]:<18} {len(ours):>5} reports · {len(theirs):>5} on sunnah.com · "
              f"{len(ours) - missing:>5} matched · same number {same:>5} · unexpected renumbering {moved} · "
              f"unmatched {missing} · sunnah.com label typos cited by our number {relabelled}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
