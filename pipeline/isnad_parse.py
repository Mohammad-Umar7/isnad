"""Read the isnad of a report from its Arabic text.

SemanticHadith tags every narrator it recognised in the Arabic text and
records them as one sequence per report (chains.jsonl). Read from the
compiler's end, that sequence is the order in which the tagged names occur in
the text, matn and the compiler's notes included. It says nothing about *how*
consecutive names are joined. The Arabic does:

  X حدثنا Y              Y taught X
  X و Y قالا حدثنا Z     X and Y are co-narrators (siblings); Z taught both
  ... ح وحدثنا W ...      tahwil: W opens a new route from the compiler
  ... رواه A و B عن C    after the matn: a corroboration, not a route

The tagged names survive in `text_ar` as spans set off by runs of two or more
spaces (the residue of the source site's narrator links). Each chain position
is aligned to one such span by name; the text between consecutive spans (the
connector) decides how the two are joined.

Every hop this module emits is one of:
  text         two mentions joined by a transmission formula, or a co-narrator
               sharing the student of the mention it is joined to by و
  story        a Companion named inside a short story before the matn
               ("sa'ala Qatadatu Anasan"); the questioner is not a hop
  speaker      a narrator named again to speak ("qala Uthman: wa Jarir"):
               the next name is his teacher, or is listed with the name
               before him on his route
  elliptical   a ح route opening with a name who cannot be the compiler's own
               teacher: heard by the compiler's teacher of the previous route
               (reconstructed)
  convergence  a ح route joining the trunk where the text says so: the same
               narrator named again, or كلاهما / جميعا / قالا ... عن X
  attested     only when the text gives no convergence point after a ح: the
               dangling route is attached to the first later narrator the
               biographical dictionaries list as its teacher (reconstructed)
  generation   as above, with no dictionary evidence: the first later
               narrator of an earlier generation (reconstructed)
  inherited    'bi-hadha al-isnad': the upper part copied from the nearest
               earlier report of the chapter that names the convergence
               narrator (reconstructed and inherited)
"""

from __future__ import annotations

import html
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# ------------------------------------------------------------------ text

_TASHKIL = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
                          "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})
_ANCHOR = re.compile(r'<?a\s+href="?RawyDetails\.php\?RawyID=(\d+)"?\s*>', re.I)
_SPAN_SEP = re.compile(r"[  \t]{2,}|\n+")
_ARABIC_START = re.compile(r"[ء-ي]")
_SPAN_END = re.compile(r" [،,:؛.؟!\"“”«»(){}\[\]]| -")
_NON_LETTER = re.compile(r"[^ء-ي]")


def clean_text(text: str | None) -> tuple[str, dict[int, int]]:
    """Unescape entities and repair the source's broken narrator anchors.

    Returns the cleaned text and {char offset of the anchored name: RawyID}.
    The RawyID is SemanticHadith's narrator number (RawyID=2905 is HN02905),
    so a narrator the source dropped at a broken anchor can be restored.
    """
    t = html.unescape((text or "").replace("&qquot;", '"')).replace("‏", " ")
    anchors: dict[int, int] = {}
    out: list[str] = []
    last = 0
    for m in _ANCHOR.finditer(t):
        out.append(t[last:m.start()])
        out.append("  ")
        anchors[sum(len(x) for x in out)] = int(m.group(1))
        last = m.end()
    out.append(t[last:])
    return "".join(out), anchors


def norm_word(w: str) -> str:
    w = _TASHKIL.sub("", w).translate(_LETTERS)
    return _NON_LETTER.sub("", w)


def words(s: str) -> list[str]:
    return [w for w in (norm_word(x) for x in s.split()) if w]


# ------------------------------------------------------------------ names

KIN = {"اب", "ابيه", "ابيها", "ابيهما", "ابيهم", "ابي", "ابوه", "اباه", "جده", "جدته", "جدي", "جدتي", "جدها",
       "عمه", "عمي", "عمها", "عمته", "امه", "امي", "امها", "خاله", "خالي", "خالته", "خالتي", "اخيه", "اخي",
       "اخته", "اختي", "اخيها", "ابنه", "ابنته", "مولاه", "مولاها", "مولاته", "زوجها", "جدتها", "ابيهن",
       "ابوها", "جديه", "عمتي", "عميه", "اهله", "اخوه", "اخويه", "ابويه", "ابيكم", "اخيهما", "امهما",
       "عمتها", "خالتها", "جدهما", "ابنها", "ابنتها", "اخاه", "مولاي", "سيده", "سيدها", "زوجه", "ابيك"}
MUBHAM = {"رجل", "رجلا", "رجلين", "رجال", "الثقه", "ثقه", "اصحابنا", "اصحابه", "بعض", "شيخ", "شيخا", "من",
          "امراه", "غيره", "غير", "اناس", "ناس", "اشياخ", "اشياخنا", "فلان", "رهط", "نفر", "جماعه", "اهل",
          "بعضهم", "رجلان", "انسان", "الثقات", "عمن", "ممن", "المشيخه", "شيوخ", "حدثت", "اخبرت", "عده",
          "صاحب", "اصحاب", "بعضنا", "جاريه", "غلام", "امراتين", "نسوه", "مشيخه", "شيخان", "اخ", "ابن"}
_STOPNAME = {"بن", "ابن", "بنت", "و", "يعني", "هو", "وهو", "هي", "وهي", "رضي", "الله", "عنه", "عنها",
             "عنهما", "عنهم", "يقال", "له", "لها"}


def _kunya(w: list[str]) -> list[str]:
    out = []
    for t in w:
        if t in ("ابا", "ابي", "ابو"):
            t = "ابو"
        elif t in ("ابن", "بن"):
            t = "بن"
        out.append(t)
    return out


def name_forms(rec: dict, ar_rows: list[dict] = ()) -> set[str]:
    """Bag of normalised name tokens a narrator is known by."""
    toks: set[str] = set()
    for key in ("name_ar", "popular_name", "teknonym", "title", "lineage", "office"):
        v = rec.get(key)
        if v:
            for part in str(v).split(","):
                toks.update(_kunya(words(part)))
    for a in ar_rows:
        vals = [a.get("name"), a.get("fame"), a.get("laqab"), a.get("kunya")]
        vals += list(a.get("variants") or []) + list(a.get("nisbas") or [])
        for v in vals:
            if v:
                toks.update(_kunya(words(str(v))))
    return {t for t in toks if t not in _STOPNAME}


def span_tokens(text: str) -> list[str]:
    w = _kunya(words(text))
    return [t for t in w if t not in _STOPNAME][:6]


def _known(t: str, forms: set[str]) -> bool:
    if t in forms or ("ال" + t) in forms or (t.startswith("ال") and t[2:] in forms):
        return True
    if len(t) > 3 and t.endswith("ا") and (t[:-1] in forms or ("ال" + t[:-1]) in forms):
        return True  # accusative tanwin: سالما, انسا
    return False


def similarity(span: list[str], forms: set[str], mubham: bool) -> float:
    if not span:
        return 0.0
    head = span[0]
    if mubham:
        h = head[1:] if head.startswith("و") else head
        return 0.8 if (head in MUBHAM or h in MUBHAM) else 0.1
    variants = [span]
    if head[:1] in ("و", "ل", "ف", "ب") and len(head) > 3:
        variants.append([head[1:]] + span[1:])
    best = 0.0
    for cand in variants:
        if cand[0] in KIN:
            best = max(best, 0.6)
            continue
        hit = sum(1 for t in cand if _known(t, forms))
        s = hit / len(cand) + (0.25 if _known(cand[0], forms) else 0.0)
        best = max(best, s)
    return best


def starts_with_conjunction(span_text: str, forms: set[str]) -> bool:
    """Does a name span begin with the conjunction و ("وَأَبَا هُرَيْرَةَ")
    rather than a name that starts with و (وكيع, وهب, ورقاء ...)?"""
    w = words(span_text)
    if not w or not w[0].startswith("و") or len(w[0]) < 2:
        return False
    head, rest = w[0], w[0][1:]
    if rest in ("ابو", "ابي", "ابا", "ابن", "بن", "عبد", "ام", "ابنه") or rest in KIN or rest in MUBHAM:
        return True
    in_head, in_rest = _known(head, forms), _known(rest, forms)
    if in_rest and not in_head:
        return True
    if in_head and not in_rest:
        return False
    # both or neither: a bare و + name is far commoner than a name in و
    return not head.startswith(("وكيع", "وهب", "وهيب", "ورقاء", "واثله", "وائل", "وبره", "وحشي", "وراد",
                                "وضاح", "واصل", "واقد", "ورد", "وفاء", "وردان", "وابصه", "وقاص"))


@dataclass
class Span:
    start: int
    end: int
    text: str


def candidate_spans(text: str) -> list[Span]:
    """Name spans: text right after a run of 2+ spaces, up to the next run of
    2+ spaces or the next punctuation mark."""
    spans: list[Span] = []
    seps = list(_SPAN_SEP.finditer(text))
    for i, m in enumerate(seps):
        s = m.end()
        e = seps[i + 1].start() if i + 1 < len(seps) else len(text)
        chunk = text[s:e]
        if not chunk or not _ARABIC_START.match(chunk[0]):
            continue
        p = _SPAN_END.search(chunk)
        if p:
            chunk = chunk[:p.start()]
        chunk = chunk.rstrip()
        if words(chunk):
            spans.append(Span(s, s + len(chunk), chunk))
    return spans


def align(ids: list[str], spans: list[Span], forms: dict[str, set[str]], mubham_ids: set[str]) \
        -> list[tuple[str, int | None, float]]:
    """Monotonic alignment of the chain (in text order) to the name spans,
    maximising total name similarity. An id may stay unaligned (penalty)."""
    n, m = len(ids), len(spans)
    toks = [span_tokens(s.text) for s in spans]
    sim = [[similarity(toks[j], forms.get(ids[i], set()), ids[i] in mubham_ids) for j in range(m)]
           for i in range(n)]
    skip_id = -0.5
    neg = float("-inf")
    dp = [[neg] * (m + 1) for _ in range(n + 1)]
    back: list[list[tuple | None]] = [[None] * (m + 1) for _ in range(n + 1)]
    for j in range(m + 1):
        dp[0][j] = 0.0
    for i in range(1, n + 1):
        dp[i][0] = dp[i - 1][0] + skip_id
        back[i][0] = ("skip_id", i - 1, 0)
        for j in range(1, m + 1):
            best, arg = dp[i][j - 1], ("skip_span", i, j - 1)
            v = dp[i - 1][j - 1] + sim[i - 1][j - 1]
            if v > best:
                best, arg = v, ("match", i - 1, j - 1)
            v = dp[i - 1][j] + skip_id
            if v > best:
                best, arg = v, ("skip_id", i - 1, j)
            dp[i][j], back[i][j] = best, arg
    out: list[tuple[str, int | None, float]] = []
    i, j = n, m
    while i > 0:
        op, pi, pj = back[i][j]
        if op == "match":
            out.append((ids[pi], pj, sim[pi][pj]))
        elif op == "skip_id":
            out.append((ids[pi], None, 0.0))
        i, j = pi, pj
    out.reverse()
    return out


# ------------------------------------------------------------------ connectors

STRONG = {
    "حدثنا", "حدثني", "حدثناه", "حدثنيه", "حدثه", "حدثها", "حدثته", "حدثتني", "حدثتنا", "حدثتهم", "حدثاه",
    "حدثاني", "حدثانا", "حدثوه", "حدثوني", "حدثونا", "حدثهم", "حدثهما", "يحدث", "يحدثه", "يحدثها", "تحدث",
    "يحدثون", "يحدثان", "حدث", "حدثت", "حدثنيها", "حدثناها", "اخبرنا", "اخبرني", "اخبرناه", "اخبرنيه",
    "اخبره", "اخبرها", "اخبرته", "اخبرتني", "اخبرتنا", "اخبراه", "اخبرهم", "اخبروه", "اخبرهما", "يخبر",
    "يخبره", "تخبر", "اخبرت", "انبانا", "انباني", "انباه", "انباناه", "نبانا", "عن", "سمعت", "سمع", "سمعه",
    "سمعها", "سمعنا", "سمعا", "سمعوا", "سمعته", "سمعتها", "سمعاه", "سمعوه", "يرفعه", "رفعه", "يبلغ", "بلغني",
    "بلغه", "كتب", "يروي", "يرويه", "روي", "قرات", "قرئ", "قري", "قراءه", "سمعتم", "حدثكم", "اخبركم",
    "حدثتنيه", "ثنا", "نا", "انا", "اخبرتهم", "حدثتهما", "حدثوهم", "يحدثهم", "يحدثنا", "حدثتها",
}
WEAK = {"قال", "قالت", "ان", "انه", "انها", "انهما", "انهم", "انهن", "يقول", "تقول", "يقولون", "ذكر",
        "ذكره", "ذكرت", "يذكر", "يذكره", "تذكر", "من", "قلت", "فقال", "فقالت", "حدث", "زعم", "يزعم", "زعمت"}
CONV = {"قالا", "قالوا", "كلاهما", "كلهما", "كليهما", "كلهم", "جميعا", "حدثاه", "اخبراه", "يقولان",
        "حدثوه", "اخبروه", "سمعاه", "سمعوه", "ثلاثتهم", "كلاهم", "جميعهم", "اربعتهم", "خمستهم", "قالتا"}
ALL_WORDS = {"كلاهما", "كلهما", "كليهما", "كلهم", "جميعا", "ثلاثتهم", "كلاهم", "جميعهم", "اربعتهم", "خمستهم"}
DUAL_WORDS = {"قالا", "حدثاه", "اخبراه", "يقولان", "سمعاه", "قالتا"}
FILLER = {
    "و", "ف", "ثم", "يعني", "هو", "وهو", "هي", "وهي", "ابن", "بن", "بنت", "رضي", "الله", "عنه", "عنها",
    "عنهما", "عنهم", "عنهن", "تعالي", "له", "لها", "لهم", "لهما", "واللفظ", "اللفظ", "لفظ", "لفظه", "في",
    "حديثه", "حديثها", "حديثهما", "حديثهم", "المعني", "معني", "واحد", "عليه", "عليها", "وانا", "اسمع",
    "لي", "لنا", "به", "بها", "وتقاربا", "وتقاربوا", "متقاربون", "متقاربان", "زاد", "وزاد", "ح", "مرفوعا",
    "صاحب", "زوج", "مولي", "مولاه", "مولاه", "ابو", "ابي", "ابا", "ام", "عبد", "وكان", "كان", "يقال",
    "اياه", "ذلك", "هذا", "ايضا", "بنحوه", "نحوه", "مثله", "بمثله", "وهذا", "الحديث", "حديث", "وفي", "قد",
    "سمعته", "يوما", "وهم", "هم", "جده", "عمه", "اخت", "ابنه", "وقال", "قاضي", "يرفعه", "حين", "رسول",
}
NEWBRANCH = {"وحدثنا", "وحدثني", "وحدثناه", "وحدثنيه", "واخبرنا", "واخبرني", "واخبرناه", "وانبانا",
             "وانباني", "وقال", "وحدثنيها", "وحدثناها", "واخبرنيه", "وثنا", "وحدثنيهما"}
MUALLAQ = {"قال", "وقال", "زاد", "وزاد", "يذكر", "ويذكر", "روي", "وروي", "رواه", "ورواه", "تابعه",
           "وتابعه", "يروي", "ويروي", "ذكر", "وذكر", "قالت", "وقالت"}
HEARD = {"كتب", "قرئ", "قري", "حدثنا", "حدثني", "اخبرنا", "اخبرني", "انبانا", "انباني", "سمعت", "وحدثنا", "وحدثني",
         "واخبرنا", "واخبرني", "وانبانا", "حدثناه", "حدثنيه", "وحدثناه", "وحدثنيه", "قرات", "قرئ", "ثنا",
         "وثنا", "حدثنيها", "وحدثنيها", "اخبرنيه", "واخبرنيه", "اخبرناه", "واخبرناه", "سمعنا"}
NOTE = {"رواه", "ورواه", "تابعه", "وتابعه", "وروي", "ويروي", "روي", "وقد", "اسنده", "ارسله", "وارسله",
        "واسنده", "وخالفه", "خالفه", "تابعهم", "رواهما", "ورواهما"}
BIHADHA = re.compile(r"(?:^| )(?:ب|في )هذا (?:الاسناد|الحديث)|(?:^| )باسناد|(?:^| )بمثل(?:ه|ها| حديث)|"
                     r"(?:^| )بمعني حديث|(?:^| )نحو حديث|(?:^| )بنحو(?:ه| حديث)|(?:^| )بهذا$|"
                     r"(?:^| )بمعناه|(?:^| )مثل حديث|(?:^| )نحوه|(?:^| )مثله|(?:^| )بهذا الاسناد")
CORR_CUES = NOTE | NEWBRANCH | {"وزاد", "زاد", "ويذكر", "وروي", "ورواه", "رواه", "تابعه", "وتابعه", "وعن", "وقال"}
PROPHET_PRE = {"زوج", "صاحب", "اصحاب", "خادم", "مولي", "صحب", "عم", "بنت", "ابنه", "ربيب", "ربيبه",
               "ابن", "مولاه", "اخت", "سبط", "خال", "اخو", "صهر", "حب", "ختن", "حبيب"}


def prophet_at(ws: list[str]) -> int | None:
    """Index of the first reference to the Prophet in a word list, ignoring
    appositions such as زوج النبي / صاحب رسول الله."""
    for i, w in enumerate(ws):
        hit = w in ("النبي", "للنبي", "بالنبي", "والنبي", "فالنبي", "النبى") or \
            (w in ("رسول", "برسول", "لرسول", "ورسول", "فرسول") and i + 1 < len(ws) and ws[i + 1] == "الله") or \
            (w in ("نبي", "بنبي", "لنبي", "ونبي") and i + 1 < len(ws) and ws[i + 1] == "الله")
        if hit and not (i > 0 and ws[i - 1] in PROPHET_PRE):
            return i
    return None


NOTE_PHRASES = (("قال", "ابو", "عيسي"), ("قال", "ابو", "داود"), ("قال", "ابو", "عبد", "الرحمن"),
                ("قال", "ابو", "عبد", "الله"), ("وفي", "الباب"), ("قال", "ابو", "الحسن"),
                ("قال", "ابن", "ماجه"), ("قال", "ابو", "بكر"), ("قال", "مسلم"), ("قال", "محمد", "بن", "اسماعيل"))


def note_at(ws: list[str]) -> int | None:
    for i, w in enumerate(ws):
        if w in NOTE and not (w == "وقد" and (i + 1 >= len(ws) or ws[i + 1] not in ("روي", "رواه"))):
            return i
        for ph in NOTE_PHRASES:
            if tuple(ws[i:i + len(ph)]) == ph:
                return i
    return None


# ------------------------------------------------------------------ parse

COMPILER = "COMPILER"
COMPILER_BORN = {"SB": 194, "SM": 204, "SD": 202, "JT": 209, "SN": 215, "IM": 209}  # AH


@dataclass
class Mention:
    nid: str
    start: int
    end: int
    text: str
    aligned: bool = True
    restored: bool = False


@dataclass
class Hop:
    teacher: str
    student: str
    via: str = "text"          # text | story | speaker | convergence | attested | generation | source
    kind: str = "heard"        # heard | muallaq (only on compiler hops)

    @property
    def reconstructed(self) -> bool:
        return self.via in ("attested", "generation", "elliptical", "source")


@dataclass
class Parsed:
    hid: str
    mentions: list[Mention]
    isnad_end: int                     # mentions[isnad_start:isnad_end] form the isnad
    hops: dict[tuple[str, str], Hop] = field(default_factory=dict)
    partial: bool = False              # ends in bi-hadha al-isnad before a Companion
    corroborations: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    dangling: list[str] = field(default_factory=list)  # route tops the text never joins
    isnad_start: int = 0
    headless: bool = False             # the record starts mid-isnad (continues the previous one)
    conns: list[str] = field(default_factory=list)  # text before each mention


class Context:
    """Narrator data the parser needs: name forms, generations, death years
    and the dictionaries' teacher lists (for the one fallback)."""

    def __init__(self, narrators: dict[str, dict], forms: dict[str, set[str]], attested,
                 died_by: dict[str, int] | None = None):
        self.nar = narrators
        self.forms = forms
        self.attested = attested
        self.mubham = {i for i, n in narrators.items() if n.get("name_ar") == "اسم مبهم"}
        # latest death year any recorded opinion allows (SemanticHadith's year
        # and the dictionary's death_min / death_max); falls back to SH's year
        self.died_by = died_by or {}

    def died(self, nid: str) -> int | None:
        d = self.died_by.get(nid)
        return d if d is not None else (self.nar.get(nid) or {}).get("death_year")

    def can_teach(self, nid: str, collection: str) -> bool:
        """Could this narrator have been the compiler's own teacher?"""
        g, d = self.gen(nid), self.died(nid)
        if g is not None and g >= 10:
            return True  # his rank says he taught them; a contrary death year is a date error
        return not ((g is not None and g <= 8) or (d is not None and d < COMPILER_BORN.get(collection, 0)))

    def gen(self, nid: str) -> int | None:
        if nid == COMPILER:
            return 99
        return (self.nar.get(nid) or {}).get("generation")


def _mentions(hid: str, raw: str | None, ids_text_order: list[str], ctx: Context) -> tuple[str, list[Mention], list[str]]:
    text, anchors = clean_text(raw)
    spans = candidate_spans(text)
    notes: list[str] = []
    al = align(ids_text_order, spans, ctx.forms, ctx.mubham)
    used = {j for _, j, _ in al if j is not None}
    ms: list[Mention] = []
    for nid, j, _s in al:
        if j is None:
            # keep the source's order: place it right after the previous mention
            pos = ms[-1].end if ms else 0
            ms.append(Mention(nid, pos, pos, "", aligned=False))
            notes.append(f"unaligned {nid}")
        else:
            sp = spans[j]
            ms.append(Mention(nid, sp.start, sp.end, sp.text))
    # restore narrators lost at a broken RawyDetails anchor
    for off, rawy in anchors.items():
        nid = f"HN{rawy:05d}"
        if nid not in ctx.nar or any(m.nid == nid for m in ms):
            continue
        for j, sp in enumerate(spans):
            if abs(sp.start - off) <= 3 and j not in used:
                ms.append(Mention(nid, sp.start, sp.end, sp.text, restored=True))
                notes.append(f"restored {nid}")
                break
    ms.sort(key=lambda m: (m.start, not m.aligned))
    return text, ms, notes


def _unknown(ws: list[str]) -> list[str]:
    return [w for w in ws if w not in STRONG | WEAK | CONV | FILLER | MUALLAQ | HEARD | NEWBRANCH]


def parse_report(hid: str, raw: str | None, ids_text_order: list[str], ctx: Context) -> Parsed:
    text, ms, notes = _mentions(hid, raw, ids_text_order, ctx)
    opener = text[: ms[0].start] if ms else text
    conns: list[str] = [opener] + [text[ms[k - 1].end: ms[k].start] for k in range(1, len(ms))]
    tail = text[ms[-1].end:] if ms else ""
    gen = ctx.gen

    # Where the isnad starts: normally at the first name. A few reports open
    # with the words themselves and give the isnad afterwards ("قال مجاهد ...
    # قال: حدثنا بذلك هناد ..."); the isnad then starts at the first name
    # introduced by a hearing formula.
    isnad_start = 0
    ows = words(opener)
    if len(_unknown(ows)) >= 2 and not set(ows) & HEARD:
        for k in range(1, len(ms)):
            if set(words(conns[k])[-4:]) & HEARD:
                isnad_start = k
                break

    # Where it ends: at the Prophet, at "bi-hadha al-isnad", at a note of the
    # compiler (رواه / تابعه / قال أبو عيسى ...), when a later narrator is
    # named after the Companion, or after a stretch of matn.
    isnad_end = len(ms)
    partial = False
    boundary_kind = "in_matn"
    for k in range(isnad_start + 1, len(ms)):
        ws = words(conns[k])
        joined = " ".join(ws)
        b = BIHADHA.search(joined)
        p = prophet_at(ws)
        nt = note_at(ws)
        gp, gm = gen(ms[k - 1].nid), gen(ms[k].nid)
        tail_cue = set(ws[-4:]) & CORR_CUES
        if b and (p is None or b.start() < len(" ".join(ws[:p]))):
            isnad_end, boundary_kind, partial = k, "wording_note", True
            break
        if p is not None:
            after = ws[p:]
            if "ح" in after and after.index("ح") <= 8:
                continue  # "عن النبي صلى الله عليه وسلم ح وحدثنا ...": another route follows
            isnad_end = k
            boundary_kind = "corroboration" if (nt is not None and nt > p) or tail_cue else "in_matn"
            break
        if nt is not None:
            isnad_end, boundary_kind = k, "corroboration"
            break
        if "ح" not in ws and gp == 1 and gm is not None and gm >= 3:
            isnad_end, boundary_kind = k, "corroboration" if tail_cue else "in_matn"
            break
        unknown = _unknown(ws)
        if len(unknown) >= 25 or (len(unknown) >= 10 and "ح" not in ws and
                                  not (gp is not None and gm is not None and gm < gp)):
            isnad_end, boundary_kind = k, "corroboration" if tail_cue else "in_matn"
            break
    if isnad_end == len(ms) and ms:
        tw = words(tail)
        p = prophet_at(tw)
        if BIHADHA.search(" ".join(tw[: p] if p is not None else tw[:12])):
            partial = True

    # A record whose first narrator cannot be the compiler's teacher does not
    # start with the compiler's own hearing: it continues the isnad of the
    # previous record ("وعن حسين ...", "وسألنا جابرا ...") or the source cut its
    # opening ("أخبرنا الأوزاعي ..." in al-Bukhari). Its bottom is missing.
    headless = False
    if ms and isnad_start < len(ms):
        n0 = ctx.nar.get(ms[isnad_start].nid) or {}
        g0, d0 = n0.get("generation"), ctx.died(ms[isnad_start].nid)
        born = COMPILER_BORN.get(hid[:2], 0)
        ows0 = words(conns[isnad_start])
        no_formula = not set(ows0[-4:]) & (HEARD | MUALLAQ)
        untagged = len(_unknown(ows)) >= 2
        taliq = bool(set(ows0[-4:]) & MUALLAQ) and not set(ows0) & HEARD  # "wa qala fulan": muallaq, complete
        impossible = (g0 is not None and (g0 <= 7 or (g0 <= 8 and (no_formula or untagged)))) or \
            (d0 is not None and d0 < born and (g0 is None or g0 <= 9))
        headless = impossible and not taliq
    res = Parsed(hid, ms, isnad_end, partial=partial, notes=notes, isnad_start=isnad_start, headless=headless,
                 conns=list(conns))
    _build(res, conns, ctx)
    _corroborations(res, conns, ctx, boundary_kind)
    return res


def _opener_kind(ws: list[str]) -> str:
    """heard, or muallaq for a "wa qala fulan" with no hearing: the formula
    nearest the name decides."""
    tail = ws[-4:]
    for i in range(len(tail) - 1, -1, -1):
        w = tail[i]
        if w in HEARD:
            return "heard"
        if w in MUALLAQ:
            nxt = tail[i + 1] if i + 1 < len(tail) else ""
            return "heard" if nxt in ("لي", "لنا") else "muallaq"
    return "heard"


def _build(res: Parsed, conns: list[str], ctx: Context) -> None:
    ms = res.mentions[res.isnad_start: res.isnad_end]
    conns = conns[res.isnad_start: res.isnad_end] + [""]
    if not ms:
        return
    hops = res.hops
    students: dict[str, set[str]] = defaultdict(set)
    teachers: dict[str, set[str]] = defaultdict(set)
    order: dict[str, int] = {}

    def reaches(a: str, b: str) -> bool:
        """Is b reachable from a following teacher -> student edges?"""
        seen, stack = set(), [a]
        while stack:
            x = stack.pop()
            if x == b:
                return True
            if x in seen:
                continue
            seen.add(x)
            stack.extend(students.get(x, ()))
        return False

    def add(t: str, s: str, via: str = "text", kind: str = "heard") -> bool:
        if t == s or (t, s) in hops:
            return False
        if reaches(s, t):  # would close a loop
            res.notes.append(f"loop skipped {t}->{s}")
            return False
        hops[(t, s)] = Hop(t, s, via, kind)
        students[t].add(s)
        teachers[s].add(t)
        return True

    gen = ctx.gen

    def min_gen(xs) -> int | None:
        g = [gen(x) for x in xs if gen(x) is not None]
        return min(g) if g else None

    group: list[str] = []
    dangling: list[str] = []
    comp_teachers: list[str] = []
    cur: dict[str, set[str]] = {}       # students given to a narrator at his latest mention
    last_open: int | None = None
    speaker: str | None = None          # "qala Uthman: wa Jarir": the next name is his teacher
    speaker_last: str | None = None     # the name the speaker's "wa Y" is listed with
    heads: list[str] = []               # the compiler's teacher opening each route
    k = 0

    def open_route(m: str, kind: str) -> None:
        nonlocal group, last_open
        add(m, COMPILER, "text", kind)
        comp_teachers.append(m)
        heads.append(m)
        cur[m] = {COMPILER}
        group = [m]
        last_open = k

    born = COMPILER_BORN.get(res.hid[:2], 0)

    def can_teach(x: str) -> bool:
        return ctx.can_teach(x, res.hid[:2])

    def leave_open() -> None:
        # a route that already reached a Companion is complete, not open
        dangling.extend(g for g in group if g not in dangling and not teachers.get(g) and gen(g) != 1)

    def place_sibling(nid: str, prev: str | None, pool: list[str] | None = None) -> str | None:
        """The narrator a co-narrator is joined to. Normally the previous name;
        for a name of a much later generation, the narrator of his rank nearer
        the compiler (al-Nasa'i: "an Hammad, wa al-Harith ibn Miskin ...").
        With `pool` (a ح route opening with "wa an"), the narrator in the pool
        whose student the dictionaries list as his, else the nearest in rank."""
        gm = gen(nid)
        if pool is not None:
            if not pool:
                return None
            for x in pool:
                if any(ctx.attested(nid, s) for s in cur.get(x, ()) if s != COMPILER):
                    return x
            return min(pool, key=lambda x: abs((gen(x) or 50) - (gm or 50)))
        if prev is None:
            return None
        g0 = gen(prev)
        if gm is None or g0 is None or gm < g0 + 2:
            return prev
        x = prev
        chain = [prev]
        while True:
            down = [s for s in cur.get(x, ()) if s != COMPILER]
            if not down:
                break
            x = down[0]
            chain.append(x)
        for x in chain:
            sx = [s for s in cur.get(x, ()) if s != COMPILER]
            if any(ctx.attested(nid, s) for s in sx):
                return x
            if COMPILER in cur.get(x, ()) and gm >= 9:
                return x
        return prev

    for k, m in enumerate(ms):
        nid = m.nid
        order.setdefault(nid, k)
        ws = words(conns[k])
        if k == 0:
            if res.headless:
                kind0 = "muallaq"
            elif not res.isnad_start and set(ws) & HEARD:
                kind0 = "heard"  # "wa haddathanahu Abu Bakr wa Abu Kurayb, qala Abu Bakr: ..."
            else:
                kind0 = _opener_kind(ws[-4:] if res.isnad_start else ws)
            open_route(nid, kind0)
            continue
        forms = ctx.forms.get(nid, set())
        conj = starts_with_conjunction(m.text, forms) if m.aligned else False
        tokens = set(ws)
        has_strong = bool(tokens & STRONG)
        has_conv = bool(tokens & CONV)
        has_trans = has_strong or has_conv or bool(tokens & WEAK)
        has_wa = "و" in tokens or any(w == "وعن" or w == "ومن" for w in ws)
        # the formula nearest the name decides: "wa qala al-akharan: haddathana
        # Ibn Wahb" is a teacher step, "wa qala li Khalifa" / "wa haddathana X"
        # open a new route
        nearest = next((w for w in reversed(ws) if w in NEWBRANCH | STRONG | HEARD | CONV), "")
        cue = nearest if nearest in NEWBRANCH else ""
        after_h = ws[len(ws) - ws[::-1].index("ح"):] if "ح" in tokens else ws[-3:]

        if speaker is not None:
            gs, gn = gen(speaker), gen(nid)
            sib = not tokens & (STRONG | WEAK | CONV | HEARD | NEWBRANCH) and (has_wa or conj)
            if sib and speaker_last is not None:
                # "qala Uthman: wa Jarir", "qala al-Hasan fi hadithihi: wa Malik":
                # Y is listed with the name before the speaker, on his route
                tgt = [x for x in cur.get(speaker_last, ()) if x == speaker or reaches(x, speaker)]
                if tgt:
                    for x in tgt:
                        add(nid, x, "speaker")
                    cur[nid] = set(tgt)
                    group = [speaker_last, nid]
                    speaker = speaker_last = None
                    continue
            if gs is None or gn is None or gn >= gs - 3:
                # a narrator named again speaks: the next name is his teacher
                add(nid, speaker, "speaker")
                cur[nid] = {speaker}
                group, speaker = [nid], None
                continue
            # "qala Musa: an abihi": his wording continues the chain above
            group = [d for d in dangling if not teachers.get(d)][-1:] or group
            for d in group:
                if d in dangling:
                    dangling.remove(d)
            speaker = None

        # al-Bukhari's "an al-Zuhri, haddathani Isma'il ...": a hearing formula
        # that introduces a narrator of the compiler's teachers' rank, far
        # younger than the name before it, opens a new route
        g_n, g_g = gen(nid), min_gen(group)
        implicit = bool(nearest in HEARD and g_n is not None and g_n >= 9 and g_g is not None and
                        g_n >= g_g + 4 and not has_conv)

        # tahwil, or an explicit new route ("wa qala li X", "wa haddathana X")
        if "ح" in tokens or implicit or (cue and can_teach(nid) and (gen(nid) is None or gen(nid) >= 9 or
                                                  (min_gen(group) is not None and gen(nid) >= min_gen(group) + 2))):
            nxt = words(conns[k + 1]) if k + 1 < len(ms) else []
            nf = next((w for w in nxt if w != "ح"), "")
            # "ha qala Muhammad: wa haddathana Mu'adh": the compiler's teacher speaks again
            if nf in NEWBRANCH and nf != "وقال" and len(words(m.text)) <= 2:
                twin = next((c for c in comp_teachers if span_tokens(m.text) and
                             all(_known(t, ctx.forms.get(c, set())) for t in span_tokens(m.text))), None)
                if twin:
                    leave_open()
                    group, speaker = [], twin
                    continue
            leave_open()
            if gen(nid) is not None and gen(nid) <= 8 and nid not in teachers and nid not in students:
                # "ha wa an Qays ibn Muslim ...", "ha wa haddathani Abu Uthman ...":
                # a route opening with a narrator who cannot be the compiler's
                # teacher is a narrator in the chain naming a second teacher.
                # The text does not say whose; the dictionaries or, failing
                # them, the generations choose, and the hop is reconstructed.
                gm = gen(nid)
                named = [x for x in reversed(list(order)) if x != nid and x in students]
                s_att = next((x for x in named if ctx.attested(nid, x) and
                              (gen(x) is None or gen(x) >= gm - 1)), None)
                s_gen = None
                if s_att is None:
                    later = [x for x in named if gen(x) is not None and gen(x) >= gm + 2]
                    s_gen = min(later, key=lambda x: gen(x)) if later else None
                target = s_att or s_gen
                if target is not None:
                    add(nid, target, "attested" if s_att else "generation")
                    cur[nid] = {target}
                    group = [nid]
                    last_open = k
                    continue
            if not can_teach(nid) and nid not in teachers and nid not in students and heads:
                # elliptical tahwil: "Abu Kurayb ... ha haddathana al-Husayn ibn
                # Ali ...": a name who cannot be the compiler's own teacher heard
                # by the compiler's teacher of the previous route (reconstructed)
                target = next((h for h in reversed(heads) if ctx.attested(nid, h)), heads[-1])
                add(nid, target, "elliptical")
                cur[nid] = {target}
                group = [nid]
                last_open = k
                continue
            kind = _opener_kind(after_h)
            if kind == "muallaq" and not res.hid.startswith("SB") and "ح" not in tokens:
                kind = "heard"  # "wa qala fulan" between Muslim's teachers is their wording
            if nid in teachers or nid in students:
                # the new route opens by naming someone already on the chain
                if nid in dangling:
                    dangling.remove(nid)
                group = [nid]
                last_open = k
                nws = set(words(conns[k + 1])) if k + 1 < len(ms) else set()
                said = next((w for w in reversed(ws) if w in HEARD | STRONG | WEAK | NEWBRANCH), "") in ("قال", "وقال")
                if said and k + 1 < len(ms) and nid in comp_teachers and not nws & (STRONG | WEAK | CONV) and (
                        "و" in nws or starts_with_conjunction(ms[k + 1].text, ctx.forms.get(ms[k + 1].nid, set()))):
                    # "ha qala Abu Bakr: wa Waki' an Isra'il": he names another teacher
                    group, speaker = [], nid
            else:
                open_route(nid, kind)
            continue

        co_teacher = False
        if cue and cue != "وقال" and nearest == cue and not has_conv and group:
            gp_, gm_ = gen(group[-1]), gen(nid)
            cannot_teach = not can_teach(nid)
            co_teacher = gp_ is not None and gm_ is not None and abs(gp_ - gm_) <= 1 and \
                not (COMPILER in cur.get(group[-1], ()) and cannot_teach)
        if has_wa and not has_trans or (conj and not has_strong and not has_conv) or co_teacher:
            # co-narrator: shares the student(s) of the mention it is joined to
            prev = group[-1] if group else None
            anchor = place_sibling(nid, prev)
            if anchor is None:
                open_route(nid, "heard")
                continue
            for st in list(cur.get(anchor, ())):
                add(nid, st, "text", hops[(anchor, st)].kind if st == COMPILER else "heard")
                if st == COMPILER:
                    comp_teachers.append(nid)
            cur[nid] = set(cur.get(anchor, ()))
            if anchor in group:
                if nid not in group:
                    group.append(nid)
            else:
                # a co-narrator of someone nearer the compiler: the open route
                # above the previous mention now waits for its convergence
                leave_open()
                group = [nid]
            continue

        # "qala Qutayba: haddathana Jarir" / "qala Ishaq: akhbarana": a narrator of
        # the compiler's teachers' rank introduced to speak is one of them
        said = next((w for w in reversed(ws) if w in HEARD | STRONG | WEAK | NEWBRANCH | CONV), "")
        gn = gen(nid)
        siblings_of_compiler = bool(group) and all(COMPILER in cur.get(g, ()) for g in group)
        if said in ("قال", "وقال") and gn is not None and group and not has_conv and can_teach(nid) and \
                ((gn >= 9 and siblings_of_compiler) or (gn >= 10 and (min_gen(group) or 0) < gn)):
            if nid in comp_teachers:
                # the compiler's teacher named again: the next name is his teacher,
                # or listed with the name before him
                speaker_last = group[-1] if group and group[-1] != nid else None
                leave_open()
                group, speaker = [], nid
            elif all(COMPILER in cur.get(g, ()) for g in group):
                add(nid, COMPILER, "text", "heard")
                comp_teachers.append(nid)
                cur[nid] = {COMPILER}
                group.append(nid)
            else:
                leave_open()
                open_route(nid, "heard")
            continue

        # story: "qala sa'ala Qatadatu Anasan", "annahu qadima ala Umar fa-qala lahu Umar"
        unknown = [w for w in ws if w not in STRONG | WEAK | CONV | FILLER]
        story = not has_strong and not has_conv and bool(unknown)
        if story:
            gm, gg = gen(nid), min_gen(group)
            if gm is not None and gg is not None and not (gm < gg or (gm == 1 and gg == 1)):
                res.notes.append(f"story mention {nid}")
                if k + 1 < len(conns):
                    conns[k + 1] = conns[k] + " " + m.text + " " + conns[k + 1]
                continue

        # a speaker named again: "qala haddathana Abu Mu'awiya, qala Uthman: wa Jarir"
        if any(reaches(g, nid) for g in group):
            speaker_last = group[-1] if group else None
            leave_open()
            group, speaker = [], nid
            continue

        # a teacher step
        given: set[str] = set()
        for g in group:
            old = [t for t in teachers.get(g, ()) if t != nid]
            go, gm = min_gen(old), gen(nid)
            if old and go is not None and gm is not None and gm <= go - 2:
                # "qala ashabuna an al-Makki an Ibn Umar": a narrator already on
                # the chain is named again and the text jumps to the source; the
                # route continues where the earlier route was left open
                tops = [x for x in _tops(g, teachers) if x != g and x != nid and
                        (gen(x) is None or gm < gen(x))]
                if tops:
                    for x in tops:
                        if add(nid, x, "convergence") and x in dangling:
                            dangling.remove(x)
                        given.add(x)
                    continue
            add(nid, g, "story" if story else "text")
            given.add(g)
        if has_conv:
            # kulluhum / jami'an / kilahuma join the routes left open; a dual or
            # plural verb (qala, qalu) only when the names just given are too few
            alls = tokens & ALL_WORDS
            need = 0 if alls else (2 if tokens & DUAL_WORDS else 3)
            room = len(dangling) if alls else max(0, need - len(group))
            slack = 1  # a route left open never joins a teacher younger than its top
            for d in list(reversed(dangling))[:room]:
                gd, gm = gen(d), gen(nid)
                if gd is None or gm is None or gm <= gd + slack:
                    if add(nid, d, "convergence"):
                        dangling.remove(d)
                        given.add(d)
        if nid in dangling:
            dangling.remove(nid)
        cur[nid] = given
        group = [nid]

    # Routes the text left open after a ح join the last route, which carries
    # the chain up to the Companion. Attach each to the first narrator of that
    # route who is of an earlier generation and whom the dictionaries list as
    # its teacher; failing that, to the first narrator of an earlier
    # generation. Both are reconstructions and are marked so.
    seq = [m.nid for m in ms]
    trunk = seq[last_open:] if last_open is not None else seq
    for d in dangling:
        if teachers.get(d):
            continue
        try:
            after = seq[seq.index(d) + 1:]
        except ValueError:
            after = seq
        gd = gen(d)
        pick, via = None, None
        pools = [[c for c in dict.fromkeys(pool) if c != d and c in after and not reaches(d, c)]
                 for pool in (trunk, after)]
        for cands in pools:  # dictionary evidence first, in the last route, then anywhere later
            pick = next((c for c in cands if ctx.attested(c, d) and
                         (gd is None or gen(c) is None or gen(c) < gd)), None)
            if pick is not None:
                via = "attested"
                break
        if pick is None and gd is not None:
            for cands in pools:
                pick = next((c for c in cands if gen(c) is not None and gen(c) < gd), None)
                if pick is not None:
                    via = "generation"
                    break
        if pick is not None:
            add(pick, d, via)
        else:
            res.notes.append(f"dangling {d}")
            res.dangling.append(d)


def _tops(x: str, teachers: dict[str, set[str]]) -> list[str]:
    """Narrators above x (following teachers) that have no teacher yet."""
    out, seen, stack = [], set(), [x]
    while stack:
        y = stack.pop()
        if y in seen:
            continue
        seen.add(y)
        ts = teachers.get(y, ())
        if not ts:
            out.append(y)
        stack.extend(ts)
    return out


def _corroborations(res: Parsed, conns: list[str], ctx: Context, kind: str) -> None:
    """Narrators named after the isnad ends: corroborations the compiler cites
    ("رواه صالح ويونس ومعمر عن الزهري"), wording notes after bi-hadha
    al-isnad, and people inside the matn. None of them becomes a hop."""
    on_route = {t for t, _ in res.hops} | {s for _, s in res.hops}
    ms = res.mentions
    notes: list[list[int]] = []
    cur: list[int] = []
    for k in range(res.isnad_end, len(ms)):
        ws = words(conns[k])
        first = next((w for w in ws if w != "ح"), "")
        unknown = [w for w in ws if w not in STRONG | WEAK | CONV | FILLER]
        if cur and (note_at(ws) is not None or first in NEWBRANCH or len(unknown) >= 6):
            notes.append(cur)
            cur = []
        cur.append(k)
    if cur:
        notes.append(cur)
    for ni, note in enumerate(notes):
        lead = words(conns[note[0]])[-12:]
        cued = note_at(lead) is not None or bool(set(lead) & CORR_CUES)
        nkind = "corroboration" if cued else (kind if ni == 0 else "in_matn")
        # inside a note, co-narrators joined by و share the next teacher named
        group: list[int] = []
        conv: dict[int, int | None] = {}
        for j, k in enumerate(note):
            ws = words(conns[k]) if j else []
            tokens = set(ws)
            sib = j > 0 and not (tokens & STRONG) and not (tokens & CONV) and (
                "و" in tokens or starts_with_conjunction(ms[k].text, ctx.forms.get(ms[k].nid, set())))
            if sib:
                group.append(k)
            else:
                for g in group:
                    conv[g] = k
                group = [k]
            conv.setdefault(k, None)
        for k, c in conv.items():
            nid = ms[k].nid
            target = ms[c].nid if c is not None else None
            if target is None and nid in on_route:
                continue  # the narrator the corroborations converge on
            res.corroborations.append({"hadith": res.hid, "narrator": nid, "converges_on": target,
                                       "kind": nkind, "note": ni, "on_route": nid in on_route})


def routes_of(res: Parsed, limit: int = 256) -> list[list[str]]:
    """Every simple path root -> ... -> COMPILER in the parsed graph."""
    teachers: dict[str, set[str]] = defaultdict(set)
    students: dict[str, set[str]] = defaultdict(set)
    for (t, s) in res.hops:
        teachers[s].add(t)
        students[t].add(s)
    first_at = {}
    for i, m in enumerate(res.mentions):
        first_at.setdefault(m.nid, i)
    out: list[list[str]] = []

    def walk(path: list[str]) -> None:
        if len(out) >= limit:
            return
        top = path[0]
        ts = sorted(teachers.get(top, ()), key=lambda x: first_at.get(x, 1e9))
        if not ts:
            out.append(path)
            return
        for t in ts:
            if t in path:
                continue
            walk([t] + path)

    comp = sorted(teachers.get(COMPILER, ()), key=lambda x: first_at.get(x, 1e9))
    for c in comp:
        walk([c, COMPILER])
    return [p[:-1] for p in out]


def sibling_joined(res: Parsed, k: int, ctx: Context) -> bool:
    """Is mention k joined to mention k-1 as a co-narrator (و with no
    transmission formula, or "و + haddathana" between narrators of a rank)?"""
    if k <= 0 or k >= len(res.mentions):
        return False
    ws = words(res.conns[k])
    t = set(ws)
    if t & (STRONG | CONV | WEAK):
        return False
    if t and t <= (NEWBRANCH | FILLER) and t & NEWBRANCH:
        return True
    return "و" in t or starts_with_conjunction(res.mentions[k].text, ctx.forms.get(res.mentions[k].nid, set()))


def grounded(res: Parsed, teacher: str, student: str, ctx: Context) -> bool:
    """Does the text join `teacher` to `student` directly: the teacher (or the
    first of the co-narrators he is listed with) is the next name after the
    student (or after the co-narrators the student is listed with)?"""
    ms = res.mentions
    lo, hi = res.isnad_start, res.isnad_end
    for it in range(lo, hi):
        if ms[it].nid != teacher:
            continue
        h = it
        while h > lo and sibling_joined(res, h, ctx):
            h -= 1
        j = h - 1
        while j >= lo:
            if ms[j].nid == student:
                return True
            if not sibling_joined(res, j, ctx):
                break
            j -= 1
    return False
