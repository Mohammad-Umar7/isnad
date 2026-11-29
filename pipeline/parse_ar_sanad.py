"""Step 2: AR-Sanad narrator data (CSV) -> data/derived/narrators_ar.jsonl.

Each AR-Sanad row is one narrator from the biographical dictionaries
(Tahdhib al-Kamal / Taqrib al-Tahdhib / al-Kashif lineage) with:
  * Ibn Hajar's verbal grade (Taqrib) and al-Dhahabi's (al-Kashif)
  * Ibn Hajar's generation (tabaqa), birth/death year (AH)
  * the cities the narrator lived in, died in and travelled to
  * the narrator's teachers and students *as listed in the dictionary*

That last field matters: it is biographical evidence of who heard from whom,
recorded independently of any single chain, so ISNAD can say whether a hop in
a chain is "biographically attested" rather than merely "recorded".

Dates are intervals, not first numbers. A death cell such as
"159 هـ أو 160 هـ أو 161 هـ أو 162 هـ" lists opinions; "121 هـ : 130 هـ" is a
decade (al-Dhahabi files deaths by decade); "بعد 120", "نحو 100", "بضع وتسعين"
are bounds or approximations; "بعد البعثة بـ 4" or "شهد بدرا وهو ابن 20 سنة"
count from an event, not from the Hijra. For birth and death each row gets:

  *_year   one value for display, or None when the source gives only a range
  *_min    earliest year any (non-refuted) opinion allows
  *_max    latest year any (non-refuted) opinion allows
  *_text   the raw Arabic, always kept
  *_basis  how *_year was chosen (see `_best`)

Years are AH; negative years are before the Hijra (Aisha's birth, about 9 BH,
is -9). We deliberately drop the dictionary's doctrinal notes (madhhab,
accusations of sectarian leaning): ISNAD analyses transmission structure, not
creed.
"""

from __future__ import annotations

import ast
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from grades import companion_status, map_grade, parse_tabaqa  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "ar_sanad_narrators.csv"
OUT = ROOT / "data" / "derived" / "narrators_ar.jsonl"

csv.field_size_limit(1 << 26)

# Death years where Ibn Hajar's Taqrib states a preference that the AR-Sanad cell does not mark
# (the cell lists the opinions in another order). Keyed by AR-Sanad id; each value is
# (year, note). Only cases checked against the Taqrib wording are listed.
TAQRIB_DEATH = {
    434: (161, "Taqrib: مات سنة إحدى وستين"),  # Sufyan al-Thawri
    192: (198, "Taqrib: مات في رجب سنة ثمان وتسعين"),  # Sufyan ibn Uyayna
    663: (179, "Taqrib: مات سنة تسع وسبعين"),  # Hammad ibn Zayd
    42: (94, "Taqrib: مات بعد التسعين; 94 is the most cited year"),  # Sa'id ibn al-Musayyib
    195: (78, "Taqrib: مات بالمدينة بعد السبعين; 78 is the most cited year"),  # Jabir ibn Abdullah
    365: (156, "Taqrib: مات سنة ست وخمسين، وقيل سبع"),  # Sa'id ibn Abi Aruba
    695: (238, "Taqrib: مات سنة ثمان وثلاثين"),  # Ishaq ibn Rahawayh
    8: (92, "Taqrib: مات سنة اثنتين، وقيل ثلاث وتسعين"),  # Anas ibn Malik
    1314: (96, "Taqrib: مات دون المائة سنة ست وتسعين"),  # Ibrahim al-Nakha'i
    874: (94, "Taqrib: مات سنة أربع وتسعين على الصحيح"),  # Urwa ibn al-Zubayr
    664: (179, "Taqrib: مات سنة تسع وسبعين"),  # Malik ibn Anas
    569: (125, "Taqrib: مات سنة خمس وعشرين، وقيل قبل ذلك بسنة أو سنتين"),  # al-Zuhri
    120: (73, "Taqrib: مات سنة ثلاث وسبعين"),  # Ibn Umar
    48: (68, "Taqrib: مات سنة ثمان وستين بالطائف"),  # Ibn Abbas
    1990: (114, "Taqrib: مات سنة أربع عشرة على المشهور"),  # Ata' ibn Abi Rabah
    110: (150, "Taqrib: مات سنة خمسين أو بعدها"),  # Ibn Jurayj
    529: (32, "Taqrib: مات سنة اثنتين وثلاثين أو في التي بعدها"),  # Ibn Mas'ud
    342: (57, "Taqrib: ماتت سنة سبع وخمسين على الصحيح"),  # Aisha
    467: (147, "Taqrib: مات سنة سبع وأربعين أو ثمان"),  # al-A'mash
    40: (154, "Taqrib: مات سنة أربع وخمسين"),  # Ma'mar ibn Rashid
    1802: (49, "Taqrib: مات شهيدا بالسم سنة تسع وأربعين، وقيل خمسين"),  # al-Hasan ibn Ali
}


def clean(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip().strip(".").strip()
    return None if v in ("", "-") else v


# ----------------------------------------------------------------- dates
_TASHKIL = re.compile("[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي",
                          "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4", "٥": "5", "٦": "6", "٧": "7",
                          "٨": "8", "٩": "9"})


def _dnorm(s: str) -> str:
    s = _TASHKIL.sub("", s).translate(_LETTERS)
    s = re.sub(r"(\d)\s*هـ?(?=\s|$|[،,.:;)])", r"\1 ", s)  # "150هـ" -> "150 "
    s = s.replace("هـ", " ")
    return re.sub(r"\s+", " ", s).strip()


_UNITS = {"واحد": 1, "سنه": 1, "سنتين": 2, "اثنتين": 2, "ثلاث": 3, "ثلاثه": 3, "اربع": 4, "اربعه": 4, "خمس": 5,
          "خمسه": 5, "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7, "ثمان": 8, "ثماني": 8, "تسع": 9, "تسعه": 9,
          "عشر": 10, "عشره": 10}
_DECADES = {"العشرين": 20, "عشرين": 20, "الثلاثين": 30, "ثلاثين": 30, "الاربعين": 40, "اربعين": 40,
            "الخمسين": 50, "خمسين": 50, "الستين": 60, "ستين": 60, "السبعين": 70, "سبعين": 70,
            "الثمانين": 80, "ثمانين": 80, "التسعين": 90, "تسعين": 90}
_HUNDREDS = {"مايه": 100, "مائه": 100, "مئه": 100, "المايه": 100, "المائه": 100, "المئه": 100, "مايتين": 200,
             "مائتين": 200, "مئتين": 200, "المايتين": 200, "المائتين": 200, "ثلاثمايه": 300, "ثلاثمائه": 300}
# Events used as dates (year AH). Only firmly dated events.
_EVENTS = [
    (r"\bبدر", (2, 2)), (r"\bاحد\b|باحد\b", (3, 3)), (r"بير معونه|بئر معونه", (4, 4)), (r"الخندق", (5, 5)),
    (r"خيبر", (7, 7)), (r"موته|مؤته", (8, 8)), (r"حنين", (8, 8)), (r"الفتح", (8, 8)), (r"اليمامه", (11, 12)),
    (r"اليرموك", (15, 15)), (r"القادسيه", (15, 16)), (r"طاعون عمواس|عمواس", (18, 18)), (r"نهاوند", (21, 21)),
    (r"الجمل", (36, 36)), (r"صفين", (37, 37)), (r"النهروان", (38, 38)), (r"قتل الحسين|كربلاء", (61, 61)),
    (r"الحره", (63, 63)), (r"الجماجم", (82, 83)),
]
_ERAS = [  # reigns and governorships, longest names first; matched only right after "khilafat / wilayat ..."
    (r"عمر بن عبد العزيز", (99, 101)), (r"يزيد بن عبد الملك", (101, 105)), (r"الوليد بن عبد الملك", (86, 96)),
    (r"الوليد بن يزيد", (125, 126)), (r"يزيد بن الوليد", (126, 126)), (r"سليمان بن عبد الملك", (96, 99)),
    (r"هشام(?: بن عبد الملك)?", (105, 125)), (r"عبد الملك(?: بن مروان)?", (65, 86)),
    (r"مروان بن محمد", (127, 132)), (r"مروان(?: بن الحكم)?", (64, 65)), (r"يزيد(?: بن معاويه)?", (60, 64)),
    (r"معاويه(?: بن ابي سفيان)?", (41, 60)), (r"ابي بكر|ابو بكر", (11, 13)), (r"عثمان(?: بن عفان)?", (23, 35)), (r"علي(?: بن ابي طالب)?", (35, 40)),
    (r"عمر(?: بن الخطاب)?", (13, 23)), (r"ابي العباس|السفاح", (132, 136)), (r"ابي جعفر|المنصور", (136, 158)),
    (r"المهدي", (158, 169)), (r"الهادي", (169, 170)), (r"الرشيد|هارون", (170, 193)), (r"الامين", (193, 198)),
    (r"المامون", (198, 218)), (r"المعتصم", (218, 227)), (r"الواثق", (227, 232)), (r"المتوكل", (232, 247)),
    (r"الحجاج", (75, 95)), (r"خالد بن عبد الله|خالد القسري", (105, 120)), (r"ابن هبيره|عمر بن هبيره", (102, 105)),
    (r"يوسف بن عمر", (120, 126)),
]
_ERA_LEAD = r"(?:خلافه|ولايه|ايام|زمن|امره|اماره|امارته|عهد|دوله|ملك)\s+(?:امير المومنين\s+)?"
_PREFERRED = re.compile(r"(?:وهو|هو|على|علي)? ?(?:الصحيح|الاصح|اصح|اثبت|المشهور|الاشهر|الاكثر|قول الاكثر)|وصححه|وبه جزم|جزم به")
_PREFER_FIRST = re.compile(r"(?:والصحيح|والاول) (?:الاول|اصح|اثبت|اشهر)|والاول اصح")
_REFUTED = re.compile(r"وهو وهم|وهذا وهم|هذا وهم|وهم منه|\bوهم\b|وهو غلط|غلط|خطا|وهو وهل|\bوهل\b|ولا يصح|ليس بشيء")
_PERSON_RELATIVE = re.compile(r"(?:قبل|بعد) (?:ابن|ابي|موت|وفاه|مقتل)(?! الحسين)\s*\S+")
_AGE = re.compile(r"(?:\bابن|\bوله|\bله|\bعن|عمره|عاش|بلغ|جاوز|ناهز|نحو من)\s*:?\s*(\d{1,3})\s*(?:سنه|سنين|عاما)")


def _num_words(s: str) -> int | None:
    """'ثلاث' -> 3, 'بثلاث سنين' -> 3."""
    for w in re.findall(r"\S+", s):
        w = re.sub(r"^ب", "", w)
        if w in _UNITS:
            return _UNITS[w]
    return None


def _era_relative(s: str) -> tuple[int, int] | None | str:
    """Dates counted from an event other than the Hijra. Returns (lo, hi), or
    'drop' when the text is relative to an undated event or person."""
    m = re.search(r"قبل (?:الهجره|هجره)[^0-9]{0,10}(\d+)|قبل (?:الهجره|هجره)((?: \S+){1,4})", s)
    if m:
        n = int(m.group(1)) if m.group(1) else _num_words(m.group(2) or "")
        if n:
            return (-n, -n)
    m = re.search(r"(?:بعد (?:البعثه|المبعث|النبوه)|من (?:البعثه|المبعث|النبوه|نبوه))[^0-9]{0,10}(\d+)", s) or \
        re.search(r"(\d+) (?:من )?(?:البعثه|المبعث|النبوه)", s)
    if not m:
        w = re.search(r"(\S+) من (?:البعثه|المبعث|النبوه)", s)
        if w and _num_words(w.group(1)):
            return (_num_words(w.group(1)) - 14, _num_words(w.group(1)) - 12)
    if m:
        n = int(m.group(1))
        return (n - 14, n - 12)  # the Bi'tha was 13 years before the Hijra (+-1)
    if re.search(r"السنه الرابعه من نبوه", s):
        return (-10, -8)
    m = re.search(r"قبل (?:البعثه|المبعث|النبوه|الوحي)[^0-9]{0,10}(\d+)", s) or \
        re.search(r"قبل (?:البعثه|المبعث|النبوه|الوحي) (\S+(?: \S+)?)", s)
    if m:
        g = m.group(1)
        n = int(g) if g and g.isdigit() else _num_words(g or "")
        if n:
            return (-(13 + n) - 1, -(13 + n) + 1)
    m = re.search(r"قبل الفيل[^0-9]{0,10}(\d+)", s)
    if m:
        n = int(m.group(1))
        return (-(53 + n) - 2, -(53 + n) + 2)
    if re.search(r"عام الفيل", s):
        return (-55, -51)
    if re.search(r"عام الهجره", s):
        return (0, 1)
    m = re.search(r"(?:شهد|يوم|في)\s+(\S+)(?: \S+)? وهو ابن (\d+)", s)
    if m:
        for rx, (lo, hi) in _EVENTS:
            if re.search(rx, m.group(1)):
                age = int(m.group(2))
                return (lo - age - 1, hi - age)
        return "drop"
    m = re.search(r"(?:توفي|قبض|مات) (?:النبي|رسول الله)[^0-9]{0,30}وهو ابن (\d+)", s)
    if m:
        age = int(m.group(1))
        return (11 - age - 1, 11 - age)
    if re.search(r"قبل وفاه النبي[^0-9]{0,30}(\d+)", s):
        n = int(re.search(r"قبل وفاه النبي[^0-9]{0,30}(\d+)", s).group(1))
        return (11 - n - 1, 11 - n + 1)
    if _PERSON_RELATIVE.search(s):
        return "drop"
    return None


def _opinion(seg: str) -> dict | None:
    """One opinion (segment) -> {'lo', 'hi', 'point', 'kind'} or None."""
    rel = _era_relative(seg)
    if rel == "drop":
        return {"lo": None, "hi": None, "point": None, "kind": "relative"}
    if rel:
        lo, hi = rel
        # converted from another era (Bi'tha, Elephant, an age at a dated event): the centre of a
        # narrow window is the display year
        return {"lo": lo, "hi": hi, "point": round((lo + hi) / 2) if hi - lo <= 4 else None, "kind": "era"}
    s = _AGE.sub(" ", seg)  # "wa-lahu 77 sana" is an age, not a year
    m = re.search(r"(\d{1,3})\s*(?::|الي|الى|-)\s*(\d{1,3})", s) or re.search(r"بين\s*(?:سنه\s*)?(\d{1,3})\s*(?:و|الي|الى)\s*(\d{1,3})", s)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        if lo <= hi <= lo + 30:
            return {"lo": lo, "hi": hi, "point": None, "kind": "bucket"}
    nums = [int(x) for x in re.findall(r"(?<!\d)(\d{1,3})(?!\d)", s)]
    nums = [n for n in nums if 0 < n <= 900]
    if not nums:
        # word decades: "بعد التسعين", "بضع وتسعين ومائة", "قبل المائة"
        dec = next((v for k, v in _DECADES.items() if re.search(r"(?:^|\s)و?" + k + r"\b", s)), None)
        hun = next((v for k, v in _HUNDREDS.items() if re.search(r"(?:^|\s)و?" + k + r"\b", s)), 0)
        if dec is None and hun and re.search(r"(?:قبل|راس|بعد) (?:ال)?(?:مايه|مائه|مئه|مايتين|مائتين|مئتين)", s):
            base = hun
            if re.search(r"قبل", s):
                return {"lo": base - 10, "hi": base - 1, "point": None, "kind": "bound"}
            if re.search(r"بعد", s):
                return {"lo": base + 1, "hi": base + 10, "point": None, "kind": "bound"}
            return {"lo": base - 2, "hi": base + 2, "point": None, "kind": "approx"}
        if dec is not None:
            base = dec + hun if hun and dec < 100 else dec
            if re.search(r"بضع|نيف", s):
                return {"lo": base + 3, "hi": base + 9, "point": None, "kind": "approx"}
            if re.search(r"بعد", s):
                return {"lo": base + 1, "hi": base + 9, "point": None, "kind": "bound"}
            if re.search(r"قبل", s):
                return {"lo": base - 9, "hi": base - 1, "point": None, "kind": "bound"}
            return {"lo": base, "hi": base, "point": base, "kind": "point"}
        for rx, (lo, hi) in _EVENTS:
            if re.search(r"(?:يوم|ب|في|استشهد|قتل|شهد|وقعه)\s*" + rx.replace(r"\b", ""), s):
                return {"lo": lo, "hi": hi, "point": lo if lo == hi else None, "kind": "event"}
        if re.search(_ERA_LEAD, s):
            for rx, (lo, hi) in _ERAS:
                if re.search(_ERA_LEAD + r"(?:" + rx + r")(?!\w)(?!\s+بن\s)", s):
                    if re.search(r"اخر", s):
                        lo = max(lo, hi - 3)
                    elif re.search(r"اول", s):
                        hi = min(hi, lo + 3)
                    return {"lo": lo, "hi": hi, "point": None, "kind": "reign"}
        if re.search(r"(?:حياه|عهد) (?:النبي|رسول الله)", s):
            return {"lo": -53, "hi": 11, "point": None, "kind": "reign"}
        return None
    n = nums[0]
    if re.search(r"(?:بضع|نيف)\s*و\s*" + str(n) + r"|" + str(n) + r"\s*(?:و\s*)?(?:بضع|نيف)", s):
        return {"lo": n + 1 if "نيف" in s else n + 3, "hi": n + 9, "point": None, "kind": "approx"}
    if re.search(r"قبيل\s*(?:سنه\s*)?" + str(n) + r"|قبل\s*(?:سنه\s*)?" + str(n) + r"\s*(?:بيسير|بقليل)", s):
        return {"lo": n - 3, "hi": n - 1, "point": None, "kind": "bound"}
    if re.search(r"قبل\s*:?\s*(?:سنه\s*)?" + str(n), s):
        return {"lo": n - 10, "hi": n - 1, "point": None, "kind": "bound"}
    if re.search(r"بعد\s*:?\s*(?:سنه\s*)?" + str(n) + r"\s*(?:بيسير|بقليل)", s):
        return {"lo": n + 1, "hi": n + 3, "point": None, "kind": "bound"}
    if re.search(r"بعد\s*:?\s*(?:سنه\s*)?" + str(n), s):
        return {"lo": n + 1, "hi": n + 10, "point": None, "kind": "bound"}
    if re.search(str(n) + r"\s*(?:او|و)\s*(?:بعدها|بعد ذلك)", s):
        return {"lo": n, "hi": n + 5, "point": n, "kind": "approx"}
    if re.search(str(n) + r"\s*(?:او|و)\s*قبلها", s):
        return {"lo": n - 5, "hi": n, "point": n, "kind": "approx"}
    if re.search(r"نحو|تقريبا|في حدود|حدود|قرابه|قريبا من|على راس|علي راس", s):
        w = 2 if re.search(r"راس", s) else 5
        return {"lo": n - w, "hi": n + w, "point": n, "kind": "approx"}
    return {"lo": n, "hi": n, "point": n, "kind": "point"}


_SPLIT = re.compile(r"\s*[،,؛;.]\s*|\s+(?=او\b)|\s+(?=(?:وقيل|ويقال|وقال|قال|وعن|وذكر|وفي كتاب|وارخه)\b)")


def _weight(seg: str) -> int:
    """How many authorities a segment cites ("qala A wa-B wa-ghayr wahid: 147")."""
    m = re.search(r"قال\s+([^:0-9]+?)\s*:", seg)
    if not m:
        return 1
    who = m.group(1)
    w = 1 + len(re.findall(r"\sو(?!هو)", who))
    if re.search(r"غير واحد|جماعه|الجمهور|الاكثر|وغيره|وغيرهما|وغيرهم", who):
        w += 2
    return w


def parse_date(raw: str | None) -> dict:
    """Arabic date cell -> {year, min, max, text, basis}."""
    out = {"year": None, "min": None, "max": None, "text": clean(raw), "basis": None}
    text = out["text"]
    if not text:
        return out
    s = _dnorm(text)
    whole_rel = _era_relative(s)
    if whole_rel == "drop" and not re.search(r"\d+\s*(?:او|،|,)", s):
        out["basis"] = "relative to another person or event; no year"
        return out
    if isinstance(whole_rel, tuple) and re.search(r"وهو ابن \d+", s) and len(re.findall(r"\d+", s)) == 1:
        # "shahida Badran, wa-huwa ibn 20 sana": one age at one dated event
        out["min"], out["max"] = whole_rel
        out["basis"] = "from his age at a dated event"
        return out
    # "ba'd al-bi'tha bi-4, aw 5 sinin": later opinions inherit the era of the first
    anchor = re.search(r"قبل (?:الهجره|هجره|البعثه|المبعث|النبوه|الوحي|الفيل)|(?:بعد|من) (?:البعثه|المبعث|النبوه)", s)
    segs = [x for x in _SPLIT.split(s) if x and x.strip()]
    ops = []
    prefer_first = bool(_PREFER_FIRST.search(s))
    for i, seg in enumerate(segs):
        if anchor and i > 0 and not _era_relative(seg) and (re.search(r"\d", seg) or _num_words(seg)):
            seg = anchor.group(0) + " " + seg
        op = _opinion(seg)
        if op is None:
            # "وصححه الخطيب" / "وهو وهم" qualify the previous opinion ("والأول أصح" is handled above)
            if _PREFER_FIRST.search(seg):
                continue
            if ops and re.search(r"(?:او|و) ?(?:بعدها|بعد ذلك)", seg) and not re.search(r"\d", seg):
                ops[-1]["hi"] += 3 if re.search(r"بقليل|بيسير", seg) else 5  # "120, aw ba'daha"
                continue
            if ops and re.search(r"(?:او|و) ?قبلها", seg) and not re.search(r"\d", seg):
                ops[-1]["lo"] -= 3 if re.search(r"بقليل|بيسير", seg) else 5
                continue
            if ops and _PREFERRED.search(seg) and not re.search(r"\d", seg):
                ops[-1]["preferred"] = True
            if ops and _REFUTED.search(seg) and not re.search(r"\d", seg):
                ops[-1]["refuted"] = True
            continue
        if op["kind"] == "relative":
            continue
        op["preferred"] = bool(_PREFERRED.search(seg)) and not _PREFER_FIRST.search(seg)
        op["refuted"] = bool(_REFUTED.search(seg)) and not op["preferred"]
        op["weight"] = _weight(seg)
        op["attributed"] = bool(re.search(r"قال\s+[^:0-9]+:", seg))
        ops.append(op)
    if prefer_first and ops:
        ops[0]["preferred"] = True
    live = [o for o in ops if not o["refuted"]] or ops
    if not live:
        out["basis"] = "no year in the text"
        return out
    out["min"] = min(o["lo"] for o in live)
    out["max"] = max(o["hi"] for o in live)
    out["year"], out["basis"] = _best(live)
    return out


def _best(live: list[dict]) -> tuple[int | None, str]:
    """Display year and how it was chosen:
    'dictionary marks it preferred' > 'single opinion' > 'approximate' >
    'most cited' > 'first of several opinions (no preference stated)';
    None with 'range only' when no opinion is a single year."""
    pref = [o for o in live if o["preferred"]]
    if pref:
        o = pref[0]
        return (o["point"], "dictionary marks it preferred") if o["point"] is not None else (None, "preferred opinion is a range")
    points = [o for o in live if o["point"] is not None]
    if not points:
        return None, "range only" if len(live) == 1 else "ranges only"
    if len(live) == 1:
        o = live[0]
        return o["point"], "single opinion" if o["kind"] in ("point", "era", "event") else "approximate"
    distinct = {o["point"] for o in points}
    if len(distinct) == 1 and len(points) == len(live):
        return points[0]["point"], "single opinion"
    # "most cited" only when the dictionary names authorities for at least two of the opinions
    if sum(1 for o in points if o["attributed"]) >= 2:
        weights = Counter()
        for o in points:
            weights[o["point"]] += o["weight"]
        top = weights.most_common(2)
        if len(top) == 1 or top[0][1] > top[1][1]:
            return top[0][0], "most cited"
    return points[0]["point"], "first of several opinions (no preference stated)"


def id_list(v: str | None) -> list[int]:
    v = clean(v)
    if not v:
        return []
    try:
        return [int(x) for x in ast.literal_eval(v)]
    except (ValueError, SyntaxError):
        return [int(x) for x in re.findall(r"\d+", v)]


def name_list(v: str | None) -> list[str]:
    v = clean(v)
    if not v:
        return []
    try:
        out = ast.literal_eval(v)
        return [s.strip() for s in out if isinstance(s, str) and s.strip()]
    except (ValueError, SyntaxError):
        return [v]


def cities(v: str | None) -> list[str]:
    v = clean(v)
    if not v:
        return []
    parts = re.split(r"[،,]", v)
    out = []
    for p in parts:
        p = re.sub(r"^(نزيل|سكن|من أهل)\s+", "", p.strip()).strip(" .")
        if p and p != "-" and p not in out:
            out.append(p)
    return out


def grade_dict(raw: str | None, critic: str, source: str, context=(), tabaqa=None,
               context_overrides: bool = False) -> dict | None:
    g = map_grade(raw, context, tabaqa, context_overrides=context_overrides)
    if g is None:
        return None
    return {
        "critic": critic,
        "source": source,
        "raw": g.raw,
        "rank": g.rank,
        "label": g.label,
        "disputed_companion": g.disputed_companion,
        "mixed": g.mixed,
        "contested": g.contested,
        "rank_min": g.rank_min,
        "rank_max": g.rank_max,
        "quoted": list(g.quoted),
        "verdict": g.verdict,
    }


def _date_fields(prefix: str, d: dict) -> dict:
    return {f"{prefix}_year": d["year"], f"{prefix}_min": d["min"], f"{prefix}_max": d["max"],
            f"{prefix}_text": d["text"], f"{prefix}_basis": d["basis"]}


# Single dates in AR-Sanad that explicit hearing in the Six Books contradicts (found in the 2026-11
# narrator audit; each is a student saying "haddathana" to a teacher the date makes impossible).
# The value is cleared, the Arabic text stays.
DATE_FIXES = {
    (562, "birth"): "AR-Sanad's 122 contradicts his hearing from Qatada (d. 117), al-Hakam (d. 113-115) and "
                    "others in both Sahihs",  # Abu Awana al-Waddah
    (4793, "death"): "AR-Sanad's 133 contradicts Affan (b. 134) and Ibn Mahdi (b. 135) saying haddathana "
                     "Sulayman ibn Kathir",  # Sulayman ibn Kathir al-Abdi
    (1135, "death"): "'about 100' contradicts Ibn Uyayna (b. 107) and Abu Awana narrating from him",  # Abu al-Juwayriya
    (1421, "birth"): "AR-Sanad's 182 contradicts 'haddathana Abd al-Warith' (d. 180) in Abu Dawud",  # Sawwar al-Anbari
}


def check_dates(rows: list[dict]) -> Counter:
    """Dates the record itself contradicts.

    * a birth later than ten years before the narrator's own death -> birth cleared
    * the curated DATE_FIXES -> cleared
    * diagnostics only: `birth_conflicts` = how many of his listed teachers (Companions
      excluded, since the lists include mursal transmission from them) died before his
      earliest birth; `death_conflicts` = how many listed students were born after his
      latest death (not computed for Companions). The dictionaries' teacher and
      student lists are too noisy to clear a date on their own.
    The raw text stays; *_basis says why a value was cleared."""
    by_id = {r["ar_id"]: r for r in rows}
    stats = Counter()

    def companion(r: dict) -> bool:
        g = r.get("grade_ibn_hajar") or {}
        return r["tabaqa"] == 1 or g.get("rank") == 1

    for r in rows:
        if r["birth_min"] is not None and r["death_max"] is not None and r["birth_min"] > r["death_max"] - 10:
            _clear(r, "birth", "conflicts with his own death date")
            stats["birth_after_death"] += 1
        for prefix in ("birth", "death"):
            why = DATE_FIXES.get((r["ar_id"], prefix))
            if why:
                _clear(r, prefix, why)
                stats["curated"] += 1
    for r in rows:
        r["birth_conflicts"] = r["death_conflicts"] = 0
        if r["birth_min"] is not None:
            r["birth_conflicts"] = sum(1 for t in r["teachers"] if t in by_id and not companion(by_id[t])
                                       and by_id[t]["death_max"] is not None
                                       and by_id[t]["death_max"] < r["birth_min"] - 1)
        if r["death_max"] is not None and not companion(r):
            r["death_conflicts"] = sum(1 for s in r["students"] if s in by_id and by_id[s]["birth_min"] is not None
                                       and by_id[s]["birth_min"] > r["death_max"] + 1)
        stats["with_conflicts"] += bool(r["birth_conflicts"] or r["death_conflicts"])
    return stats


def _clear(r: dict, prefix: str, why: str) -> None:
    r[f"{prefix}_year"] = r[f"{prefix}_min"] = r[f"{prefix}_max"] = None
    r[f"{prefix}_basis"] = "cleared: " + why


def main() -> int:
    if not RAW.exists():
        print("missing data/raw/ar_sanad_narrators.csv - run pipeline/download.py first")
        return 1
    rows = []
    with RAW.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            ar_id = int(r["id"])
            tabaqa = parse_tabaqa(r["tabaqa"])
            ih_raw, dh_raw = r["Ibnhajar_rank"], r["zahabi_rank"]
            ih_companion = companion_status(ih_raw) in ("affirmed", "disputed")
            birth, death = parse_date(r["birth_year"]), parse_date(r["death_year"])
            if ar_id in TAQRIB_DEATH:
                y, note = TAQRIB_DEATH[ar_id]
                death["year"], death["basis"] = y, note
                death["min"] = min(x for x in (death["min"], y) if x is not None)
                death["max"] = max(x for x in (death["max"], y) if x is not None)
            row = {
                "ar_id": ar_id,
                "name": clean(r["name"]),
                "variants": name_list(r["namings"]),
                "fame": clean(r["shuhra"]),
                "laqab": clean(r["laqab"]),
                "nisbas": [s.strip() for s in re.split(r"[،,]", clean(r["nasab"]) or "") if s.strip()],
                "kunya": clean(r["kunia"]),
                "kinship": clean(r["selat_karaba"]),
                **_date_fields("birth", birth),
                **_date_fields("death", death),
                "tabaqa": tabaqa,
                "tabaqa_raw": clean(r["tabaqa"]),
                "lived": cities(r["living_city"]),
                "died_in": cities(r["death_city"]),
                "travelled": cities(r["journey_city"]),
                "grade_ibn_hajar": grade_dict(ih_raw, "Ibn Hajar al-Asqalani", "Taqrib al-Tahdhib",
                                              (r["tabaqa"], dh_raw), tabaqa),
                "grade_dhahabi": grade_dict(dh_raw, "al-Dhahabi", "al-Kashif", (r["tabaqa"], ih_raw), tabaqa,
                                            context_overrides=ih_companion),
                "teachers": id_list(r["narrated_from"]),
                "students": id_list(r["narrated_to"]),
            }
            rows.append(row)
    date_stats = check_dates(rows)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    ids = {r["ar_id"] for r in rows}
    dangling = sum(1 for r in rows for t in r["teachers"] if t not in ids)
    edges = sum(len(r["teachers"]) for r in rows)
    print(f"{len(rows):,} narrators -> {OUT.relative_to(ROOT)}")
    print(f"teacher links: {edges:,} ({dangling} point outside the table)")
    print(f"with Ibn Hajar grade: {sum(1 for r in rows if r['grade_ibn_hajar'])}, "
          f"al-Dhahabi: {sum(1 for r in rows if r['grade_dhahabi'])}, "
          f"death year: {sum(1 for r in rows if r['death_year'] is not None)} "
          f"(interval only: {sum(1 for r in rows if r['death_year'] is None and r['death_min'] is not None)}), "
          f"tabaqa: {sum(1 for r in rows if r['tabaqa'])}")
    print("death basis:", dict(Counter(r["death_basis"].split(":")[0] if r["death_basis"] else None for r in rows)))
    print("date conflicts cleared:", dict(date_stats))
    print("top cities lived:", Counter(c for r in rows for c in r["lived"]).most_common(12))
    return 0


if __name__ == "__main__":
    sys.exit(main())
