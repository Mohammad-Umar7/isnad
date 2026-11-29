"""Separate a report's matn (the transmitted words) from its isnad, and turn
text into comparable shingles.

The Arabic text of a report starts with its chain ("haddathana X, 'an Y,
'an Z, qala: qala rasulullah ...") and then gives the matn. The source marks
every linked narrator name with two or more spaces on each side, so the chain
can be read as a run of transmission verbs (haddathana, akhbarana, 'an,
anna, sami'tu ...) and names. `split_matn` walks that run from the start of
the text and takes the matn from where it ends:

1. the chain is parsed first, including tahwil ("ح") switches to a second
   chain; whatever follows the last narrator is the remainder;
2. the lead-in ("radiya Allahu 'anhu, qala: qala rasulullah salla Allahu
   'alayhi wa sallam:") is skipped;
3. a remainder that only points back to an earlier report ("bi-hadha
   al-isnad", "mithlahu", "nahwahu", "bi-ma'nahu", "fa-dhakara al-hadith")
   has no matn of its own: reason ``cross_reference``;
4. a chain with nothing after it has reason ``isnad_only``;
5. otherwise the matn is the quoted span when the quotation opens right after
   the lead-in, else the remainder up to the compiler's own note ("qala Abu
   'Isa", "qala Abu Dawud", "wa fi al-bab").

A matn is never allowed to start with a transmission verb: if it does, the
chain is parsed again from there, and if that fails the report is marked
``isnad_only`` instead of returning isnad text as matn.

Shingles are runs of three consecutive folded words. Two reports that share a
large share of their shingles transmit (nearly) the same words; that is how
ISNAD finds the same report across collections, and how the verification gate
finds the closest real report for a claimed quotation. Editorial additions
("surat al-Baqara ayat 178", the "0 ... 0" Quran-reading markers, footnote
digits) are left out of the folded text used for matching (`fold_matn`); the
display text keeps them.
"""

from __future__ import annotations

import html
import re
from typing import Iterable, NamedTuple

from .arabic import fold

_QUOTES = re.compile(r'["“”«»]')
_STOP = {"و", "في", "من", "علي", "الي", "عن", "ان", "قال", "ما", "لا", "يا", "ثم", "فقال", "قالت"}


def clean(text: str | None) -> str:
    # the source has a few misspelt entities ("&qquot;") besides the usual ones
    return html.unescape((text or "").replace("&qquot;", '"')).replace("‏", " ").strip()


# --- source defects ---------------------------------------------------------

# a few narrator links lost their "<" and leaked into the text:
#   'عَنِ a href="RawyDetails.php?RawyID=4506">الْأَعْرَجِ', 'نَافِعٌa>', 'الزُّهْرِيِّ/a>'
# The replacement keeps the two-space mention markup the parser relies on.
_ANCHOR = re.compile(r'\s?a href="RawyDetails\.php\?RawyID=\d+">\s?')
_ANCHOR_END = re.compile(r"\s?/?a>")
_STRAY_ID = re.compile(r"\s?\bL\d+\b")          # JT-HD1235: "إِبْرَاهِيمَ L8387 ،"
_TRAIL_S = re.compile(r"(?<=[.\s])s\s*$")        # "عَنْ  أَبِيهِ  .s"

# isnad verbs the source sometimes repeats ("حَدَّثَنَا حَدَّثَنَا  مُحَمَّدُ")
_DOUBLED = {
    "حدثنا", "حدثني", "اخبرنا", "اخبرني", "انبانا", "انباني",
    "وحدثنا", "وحدثني", "واخبرنا", "واخبرني", "وانبانا",
    "حدثناه", "وحدثناه", "حدثنيه", "وحدثنيه", "اخبرناه", "واخبرناه", "اخبرنيه", "واخبرنيه",
}
_WORD = re.compile(r"\S+")


def strip_markup(text: str) -> str:
    """Remove the leaked anchor fragments; nothing else in the text changes."""
    text = _ANCHOR.sub("  ", text)
    text = _ANCHOR_END.sub("  ", text)
    text = _STRAY_ID.sub("", text)
    return _TRAIL_S.sub("", text)


def collapse_doubled_verbs(text: str) -> str:
    """'حدثنا حدثنا  X' -> 'حدثنا  X' (the repeated verb is a source defect).
    Only isnad verbs are collapsed; 'قال قال' is ordinary Arabic and stays."""
    toks = list(_WORD.finditer(text))
    out, last = [], 0
    for a, b in zip(toks, toks[1:]):
        fa = fold(a.group())
        if fa in _DOUBLED and fold(b.group()) == fa:
            out.append(text[last:a.start()])
            last = b.start()
    out.append(text[last:])
    return "".join(out)


def normalise_text(text_ar: str | None) -> str:
    """The display text of a report: entities decoded, leaked markup removed,
    doubled isnad verbs collapsed. Offsets from `split_matn` refer to it."""
    return collapse_doubled_verbs(strip_markup(clean(text_ar)))


# --- the chain grammar ------------------------------------------------------

class _Tok(NamedTuple):
    start: int
    end: int
    f: str      # folded form ("" for punctuation)
    gap: int    # whitespace before the token (>= 2 marks a linked name)


def _tokenise(text: str) -> list[_Tok]:
    out, prev = [], 0
    for m in _WORD.finditer(text):
        out.append(_Tok(m.start(), m.end(), fold(m.group()), m.start() - prev))
        prev = m.end()
    return out


# verbs that always introduce a narrator
_TV_STRICT = re.compile(
    r"^(?:[وف]?(?:حدث|اخبر|انبا|نبا)(?:نا|ني|ناه|نيه|ه|هم|ها|هما|اه|اهم|وه|وا|ت|تم|كم|ك|ته|تها|تهم|تني|تنا|اني|انا)"
    r"|و?ثنا|و?ثني)$")
# words that introduce a narrator only when a name follows
_TV_WEAK = {
    "عن", "وعن", "ان", "وان", "انه", "انها", "انهما", "انهم", "سمعت", "سمعنا", "سمع", "سمعا",
    "سمعه", "سمعته", "سمعتها", "سمعاه", "قال", "قالت", "وقال", "وقالت", "قالا", "قالوا",
    "يقول", "تقول", "يقولان", "يحدث", "تحدث", "يخبر", "حدث", "اخبر", "ح", "وح",
    "حدثه", "اخبره", "حدثاه", "اخبراه", "يعني", "وهو", "هو", "عنه", "عنها", "يروي",
    "تابعه", "وتابعه", "حفظناه", "حفظته", "حفظت", "حفظ", "وانما",
}
# narrators named only by kin or as anonymous; they follow 'an / haddathana
_KIN = {
    "ابيه", "ابيها", "ابي", "امه", "امها", "جده", "جدته", "جدي", "عمه", "عمي", "خاله", "خالته",
    "اخيه", "اخته", "مولاه", "مولاته", "عم", "عمته", "رجل", "رجلا", "رجال", "رجالا", "امراه",
    "شيخ", "بعض", "اصحابه", "اصحابنا", "اهل", "ناس", "اشياخه", "اشياخنا", "غير", "واحد", "ثقه",
    "فلان",
}
# words between two narrators that do not end the chain
_GLUE = {
    "رضي", "الله", "عنه", "عنها", "عنهما", "عنهم", "يعني", "وهو", "هو", "ابن", "بن", "كلاهما",
    "كلهم", "جميعا", "قالا", "قالوا", "يقولان", "واللفظ", "لفظ", "له", "لابي", "لابن", "قراءه",
    "قري", "عليه", "فيما", "وانا", "اسمع", "مره", "اخري", "مرفوعا", "يرفعه", "رفعه", "يبلغ",
    "به", "ح", "وح", "ايضا", "جميعهم", "معا", "من", "كل", "هولاء", "هوولاء", "كلهما", "مولي",
    "وغيره", "وغيرها", "السلام", "لنا", "لي",
    "صلي", "وسلم",   # a salawat after a name inside the chain ("ابن عم نبيكم ﷺ يعني ابن عباس")
}
# words that never start a narrator name
_NOT_NAME = {
    "رسول", "النبي", "نبي", "الله", "رسوله", "صلي", "عليه", "وسلم", "رضي", "قال", "قالت",
    "يقول", "تقول", "ان", "انه", "عن", "بهذا", "بذلك", "بمثله", "مثله", "نحوه", "بنحوه",
    "بمعناه", "معناه", "باسناده", "في", "الي", "ما", "لا", "لم", "من", "يا", "اذا",
    "كان", "كانت", "قد", "لقد", "ثم", "حتي", "فقال", "فقالت", "و", "او", "اي", "هذا", "هذه",
}
_NAME_LINK = {"بن", "ابن", "بنت", "ابي", "ابو", "ابا", "ام", "عبد", "ذي", "ذو", "اخي", "مولي", "عم"}
_SAMI = re.compile(r"^[وف]?(?:سمع|يسمع|تسمع)(?:ت|نا|ا|وا|ه|ته|تها|اه|وه|تهم|هم|ها|تم)?$")
# words that end a linked name whose closing markup is missing
_NAME_STOP = {
    "عن", "وعن", "ان", "انه", "انها", "قال", "قالت", "قالا", "قالوا", "يقول", "رضي", "في", "فى",
    "بهذا", "بذلك", "بمثله", "مثله", "نحوه", "بنحوه", "بمعناه", "معناه", "باسناده", "باسناد",
    "كلاهما", "كلهم", "جميعا", "وليس", "ولم", "لم", "ليس", "سمع", "سمعت", "فذكر", "وذكر",
}
_HONORIFIC = {"رضي", "الله", "عنه", "عنها", "عنهما", "عنهم"}
_LEAD = {
    "قال", "قالت", "قالا", "قالوا", "يقول", "تقول", "يقولان", "انه", "انها", "انهما", "انهم",
    "يرفعه", "رفعه", "مرفوعا", "وقال", "وقالت", "يحدث", "يحدثه", "تحدث", "يخبر", "يخبره",
}
_PROPHET_LEAD = _LEAD | {"عن", "ان", "سمعت", "سمع", "سمعنا", "رسول", "النبي", "نبي", "الله", "من",
                         "اصحاب", "وغيره", "وغيرها", "بعض", "ازواج", "زوج", "لي", "لنا",
                         "له", "لها", "لهم",
                         "سالت", "سال", "سالنا", "سيل", "يحدث", "يخبر", "حدثنا", "اخبرنا"}
_SALAWAT = ("صلي", "الله", "عليه", "وسلم")

# the remainder only refers to another report
_XREF = re.compile(
    r"^(?:بهذا|بهذه|بذلك|بذا|بمثله|بمثلها|بمثل|مثله|مثلها|بنحوه|بنحوها|بنحو|نحوه|نحوها|كنحو|كمثل|"
    r"بمعناه|بمعناها|بمعني|معناه|معناها|باسناده|باسنادها|باسنادهما|باسناد|بالاسناد|"
    r"مثل (?:ذلك|حديث|حديثه|حديثهم|حديثها|حديثهما|هذا الحديث|رواي)|"
    r"نحو (?:ذلك|حديث|حديثه|حديثهم|حديثها|هذا الحديث|من حديث|رواي)|"
    r"معني (?:حديث|حديثه|حديثهم|ذلك|هذا الحديث)|"
    r"(?:ف|و)?(?:ذكر|يذكر|ساق|نحا) (?:الحديث|هذا الحديث|نحوه|مثله|معناه|بمعناه|نحو|مثل|معني|"
    r"حديث|الحديثين|القصه|بقيه|بهذا|بعض|نحوا|بنحوه|بمثله|باسناده)|"
    r"ذكر هذا|في (?:هذا الحديث|هذه القصه|هذا الخبر|حديثه)|يعني (?:مثله|نحوه|بمثله|بنحوه))")
_XREF_ANY = re.compile(r"(?:^| )(?:بهذا الاسناد|باسناده|باسناد|بمثله|مثله|نحوه|بنحوه|كنحو|بمعناه|بذلك)(?: |$)")
# a report that gives its first words and then points back to another one
_XREF_SOON = re.compile(
    r"(?:^| )(?:(?:و|ف|ثم )?(?:ساق|ذكر) (?:الحديث|نحوه|مثله|معناه|بمعناه|بقيه|نحو|مثل|معني)|"
    r"بمثل حديث|بنحو حديث|نحو حديث|مثل حديث|بمعني حديث|بهذا الاسناد|بهذا الحديث|بقيه الحديث)(?: |$)")
# the compiler's own comment after the report
_NOTE = re.compile(r"^(?:قال ابو عيسي|وفي الباب|قال ابو داود|قال ابو عبد الرحمن|قال ابو عبد الله|"
                   r"قال ابو الحسن|هذا حديث (?:حسن|صحيح|غريب)|و?تابعه )")


class Matn(NamedTuple):
    matn: str          # display text of the matn ("" when there is none)
    start: int         # offsets into normalise_text(text_ar); -1 when no matn
    end: int
    reason: str | None  # None, "empty", "isnad_only" or "cross_reference"


def _is_tv(f: str) -> bool:
    return bool(_TV_STRICT.match(f)) or f in _TV_WEAK or bool(_SAMI.match(f))


def _name_end(toks: list[_Tok], j: int, marked: bool) -> int:
    """Index just after the narrator name starting at toks[j]."""
    n = len(toks)
    k = j + 1
    if marked:
        # a linked name runs to the next double space, punctuation or verb
        while k < n and k - j < 14:
            t = toks[k]
            if t.gap >= 2 or not t.f or _TV_STRICT.match(t.f) or t.f in _NAME_STOP:
                break
            k += 1
        return k
    # an unlinked name: ism (+ link + name)* (+ nisba)*
    while k < n and k - j < 10:
        prev, t = toks[k - 1].f, toks[k].f
        if (prev in _NAME_LINK or t in _NAME_LINK or prev in ("عبيد", "عبد", "وعبد", "وعبيد")
                or (t.startswith("ال") and t not in _NOT_NAME and t not in _HONORIFIC)):
            k += 1
            continue
        break
    return k


def _name_starts(toks: list[_Tok], j: int, intro: str | None, after: str | None,
                 names, marked_text: bool) -> bool:
    """Does a narrator name start at toks[j]? `intro` is the strongest verb
    before it ("strict", "an", "weak" or None); `after` says whether the
    previous chain element was a "marked" or "unmarked" name (None: none)."""
    t = toks[j]
    if not t.f or t.f in _NOT_NAME or t.f in _HONORIFIC or _TV_STRICT.match(t.f):
        return False
    if intro is None:
        # a co-narrator ("  وأبو بكر بن أبي شيبة") or a name in apposition to
        # an unlinked kinship term ("عن عم أبيه  معاذ بن رفاعة")
        if t.f.startswith("و") and after is not None and len(t.f) > 2:
            nxt = toks[j + 1].f if j + 1 < len(toks) else ""
            if t.gap >= 2 or nxt in ("بن", "ابن") or (names and t.f[1:] in names):
                return True
        return t.gap >= 2 and after == "unmarked"
    if t.gap >= 2:
        return True
    if t.f in _KIN and (intro != "weak" or t.f not in ("رجل", "رجلا", "امراه")):
        return True
    if intro in ("strict", "an") and not marked_text:
        return True     # the text has no name markup: trust the verb
    if intro == "strict":
        return True
    # an unlinked name after 'an / anna / qala: accept known name words only
    return t.f in ("ابا", "ابو", "ابي", "ابن", "عبد", "ام", "بنت") or bool(names) and t.f in names


_RANK = {None: 0, "weak": 1, "an": 2, "strict": 3}
_LABEL = {"موقوف", "مرفوع", "مقطوع", "قدسي", "مرسل"}          # "حديث موقوف" heading a text
_READ = {"قرات", "قرانا", "قري", "قرا", "وقرات", "قراءه"}     # "qara'tu 'ala X"
_ANNA = {"ان", "وان", "انه", "انها", "انهما", "انهم"}
_TOLD_HIM = re.compile(r"^[وف]?(?:حدث|اخبر|انبا)(?:ه|هم|ها|هما|اه|اهم|وه)$")


def _intro(f: str) -> str | None:
    if _TV_STRICT.match(f):
        # "akhbarahu" (told him) follows the name it belongs to
        return "weak" if _TOLD_HIM.match(f) else "strict"
    if f in ("عن", "وعن", "تابعه", "وتابعه", "حفظناه", "حفظته", "حفظت", "حفظ") or _SAMI.match(f):
        return "an"
    if f in _TV_WEAK and f not in _GLUE:
        return "weak"
    return None


def _isnad_end(toks: list[_Tok], i: int, names, text: str = "") -> int:
    """Token index where the chain that starts at toks[i] ends (i when the
    text at i is not a chain)."""
    n = len(toks)
    marked_text = any(t.gap >= 2 for t in toks[i + 1: i + 8])
    last = i
    after = None          # kind of the previous name
    anna = None           # index of "anna" when it introduced the last name
    while i < n:
        j, intro, tahwil, anna_here, speech = i, None, False, None, False
        quote = False
        while j < n and (not toks[j].f or toks[j].f in _GLUE or _is_tv(toks[j].f)
                         or toks[j].f in _READ and j + 1 < n and toks[j + 1].f == "علي"):
            f = toks[j].f
            if f in _READ and j + 1 < n and toks[j + 1].f == "علي":
                intro = "an" if _RANK[intro] < 2 else intro
                j += 2
                continue
            if j > i and toks[j].gap >= 2 and not _is_tv(f) and f not in _HONORIFIC and f:
                break   # a linked name that starts with "ابن", "بن" ...
            if not f and _QUOTES.search(text, toks[j].start, toks[j].end):
                quote = True    # an opening quotation mark: the matn begins
                break
            if f in ("ح", "وح"):
                tahwil = True
            k = _intro(f)
            if _RANK[k] > _RANK[intro]:
                intro = k
            if f in _ANNA and anna_here is None:
                anna_here = j
            elif k is not None:
                speech = True
            j += 1
        if j >= n or quote:
            break
        if _name_starts(toks, j, intro, after, names, marked_text):
            marked = toks[j].gap >= 2
            k = _name_end(toks, j, marked)
            anna = anna_here if intro == "weak" and anna_here is not None and not speech else None
            last = i = k
            after = "marked" if marked else "unmarked"
            continue
        if after is None:
            break
        # a short note inside the chain ("فيما قرئ عليه", "واللفظ لابن المثنى")
        # or the first route's partial matn before a tahwil: the chain goes on
        # if a transmission verb and a name follow soon
        k, unknown, saw_h = j, 0, tahwil
        while k < n and unknown <= 16:
            f = toks[k].f
            if f in ("ح", "وح", "واللفظ", "اللفظ"):
                saw_h = True    # a tahwil, or a note on whose wording this is
            elif _TV_STRICT.match(f) or (f in ("عن", "وعن") and unknown <= (3 if marked_text else 1)):
                break
            elif f and f not in _GLUE and f not in _TV_WEAK and f not in _NAME_LINK:
                unknown += 1
            elif not f and _QUOTES.search(text, toks[k].start, toks[k].end):
                break
            k += 1
        verb = toks[k].f if k < n else ""
        limit = 3 if marked_text or _TV_STRICT.match(verb) else 1
        if k < n and (unknown <= limit or saw_h and _TV_STRICT.match(verb)) and _intro(verb) in ("strict", "an"):
            m = k + 1
            while m < n and not toks[m].f:
                m += 1
            kind = "strict" if _TV_STRICT.match(verb) else "an"
            name_next = m < n and (toks[m].gap >= 2 or kind == "strict" or not marked_text)                 and _name_starts(toks, m, kind, "marked", names, marked_text)
            verb_next = m < n and kind == "strict" and _is_tv(toks[m].f)
            if name_next or verb_next:
                i = k
                continue
        # "عن جابر أن معاذ بن جبل صلى بأصحابه": a name brought in by "anna"
        # and followed by what he did, not by a transmission verb, is the
        # subject of the report; the matn starts at "anna"
        if anna is not None and not speech and _intro(toks[j].f) is None:
            return anna
        break
    return last


def _skip_words(toks: list[_Tok], s: int, end: int) -> int:
    while s < end:
        f = toks[s].f
        if f in _LEAD and s + 1 < end and toks[s + 1].f in ("له", "لها", "لهم", "لي", "لنا"):
            s += 2      # "qala lahu:"
        elif not f or f in _LEAD:
            s += 1
        elif f == "رضي" and s + 2 < end and toks[s + 1].f == "الله" and toks[s + 2].f in _HONORIFIC:
            s += 3
        elif f == "يبلغ" and s + 1 < end and toks[s + 1].f == "به":
            s += 2
        elif f in ("عليه", "عليها", "عليهما") and s + 1 < end and toks[s + 1].f == "السلام":
            s += 2
        elif f in ("ام", "زوج") and s + 1 < end and toks[s + 1].f in ("المومنين", "النبي"):
            s += 2
        elif f == "صلي" and tuple(t.f for t in toks[s:s + 4]) == _SALAWAT:
            s += 4      # what is left of "zawj al-nabi salla Allahu 'alayhi wa sallam"
        else:
            break
    return s


_SPEECH = {"قال", "قالت", "يقول", "تقول", "فقال", "فقالت", "وقال", "سمعت", "سمع", "سمعنا",
           "يحدث", "يخبر", "سالت", "سال", "سالنا", "سيل", "يقولان", "قالا", "قالوا"}


def _skip_lead(toks: list[_Tok], s: int, end: int, text: str) -> tuple[int, int]:
    """Skip the lead-in before the reported words. Returns (full, display):
    `full` also skips "an al-nabi / anna rasul Allah salla Allahu 'alayhi wa
    sallam" whatever follows (used to spot cross-references); `display` skips
    it only before speech ("qala rasul Allah ...:"), so a narrative ("anna
    rasul Allah ... marra bi-rajul") keeps its subject."""
    s0 = s
    s = disp = _skip_words(toks, s, end)
    for _ in range(2):
        found = False
        for p in range(s, min(end - 3, s + 10)):
            if tuple(toks[q].f for q in range(p, p + 4)) == _SALAWAT:
                if all(not toks[q].f or toks[q].f in _PROPHET_LEAD or _TV_STRICT.match(toks[q].f)
                       or _SAMI.match(toks[q].f) for q in range(s, p)):
                    after = _skip_words(toks, p + 4, end)
                    speech = any(toks[q].f in _SPEECH for q in range(s0, p))
                    speech = speech or any(toks[q].f in _SPEECH for q in range(p + 4, min(end, p + 7)))
                    gap = text[toks[p + 3].end: toks[after].start] if after < end else ""
                    speech = speech or ":" in gap or bool(_QUOTES.search(gap))
                    if speech:
                        disp = after
                    s, found = after, True
                break
        if not found:
            break
    return s, disp


def _head(toks: list[_Tok], s: int, end: int, k: int = 6) -> str:
    out = []
    while s < end and len(out) < k:
        if toks[s].f:
            out.append(toks[s].f)
        s += 1
    return " ".join(out)


_INTRO_WORDS = {"صلي", "عليه", "وسلم", "يخطب", "وهو", "علي", "المنبر", "في", "و", "ان", "انه",
                "عن", "ما", "لا", "يا", "ثم", "فقال", "فقالت", "الناس", "لنا", "لي", "له", "لهم"}


def _is_intro_word(f: str) -> bool:
    """Words of an introduction like "'ala al-minbar, qala: sami'tu rasul
    Allah ... yaqulu:" as opposed to narrative."""
    return (f in _INTRO_WORDS or f in _LEAD or f in _PROPHET_LEAD or f in _SPEECH
            or bool(_TV_STRICT.match(f)) or bool(_SAMI.match(f)))


def starts_with_isnad(matn: str | None) -> bool:
    """True when a text begins with a transmission formula (حدثنا، أخبرنا،
    عن فلان ...) rather than with reported words. 'حدثنا رسول الله' is a
    Companion speaking and does not count."""
    w = [t for t in fold(matn).split() if t]
    if not w:
        return False
    nxt = w[1] if len(w) > 1 else ""
    if w[0] in ("ح", "وح", "تابعه", "وتابعه"):
        return True
    if _TV_STRICT.match(w[0]):
        return nxt not in ("رسول", "النبي", "نبي", "الله")
    if w[0] in ("عن", "وعن"):
        return bool(nxt) and nxt not in _NOT_NAME
    return False


def split_matn(text_ar: str | None, names: Iterable[str] | None = None) -> Matn:
    """Find the matn of an Arabic report.

    `names` is an optional set of folded words that occur in narrator names;
    it helps with the few texts whose names are not marked up."""
    text = normalise_text(text_ar)
    if not fold(text):
        return Matn("", -1, -1, "empty")
    names = names if names is None or isinstance(names, (set, frozenset)) else set(names)
    toks = _tokenise(text)
    n = len(toks)
    # a few texts open with the source's label ("حديث موقوف", "حديث مرفوع")
    first = 2 if n > 2 and toks[0].f == "حديث" and toks[1].f in _LABEL else 0
    s = _isnad_end(toks, first, names, text)
    chained = s > first
    q0 = toks[s - 1].end if s > 0 else 0
    if not chained:
        s = first
    for _ in range(4):
        full, s = _skip_lead(toks, s, n, text)
        if full >= n:
            return Matn("", -1, -1, "isnad_only" if chained else "empty")
        if _XREF.match(_head(toks, full, n)):
            return Matn("", -1, -1, "cross_reference")
        if starts_with_isnad(_head(toks, full, n)):
            s = full
        elif not starts_with_isnad(_head(toks, s, n)):
            break
        # the chain parse stopped early: parse again from here
        e = _isnad_end(toks, s, names, text)
        if e == s:
            # an unparsable chain: drop the verb and the words up to the next comma
            e = s + 1
            while e < n and toks[e].f and e - s < 9:
                e += 1
        s, chained = e, True
        q0 = toks[s - 1].end
    else:
        return Matn("", -1, -1, "isnad_only")

    # the compiler's comment ends the matn
    end = n
    for k in range(s + 6, n):
        if toks[k].f in ("قال", "وفي", "هذا", "تابعه", "وتابعه") and _NOTE.match(_head(toks, k, n, 4)):
            end = k
            while end > s + 1 and (not toks[end - 1].f or toks[end - 1].f in ("قال", "و")):
                end -= 1
            break
    rest = [t.f for t in toks[full:end] if t.f]
    if chained and (len(rest) < 12 and _XREF_ANY.search(" ".join(rest))
                    or _XREF_SOON.search(" ".join(rest[:25]))):
        return Matn("", -1, -1, "cross_reference")
    if not rest:
        return Matn("", -1, -1, "isnad_only")

    a, b = toks[s].start, toks[end - 1].end
    marks = [m.start() for m in _QUOTES.finditer(text, min(q0, a), b)]
    if len(marks) >= 2:
        before = sum(1 for t in toks[s:end] if t.f and t.end <= marks[0] and not _is_intro_word(t.f))
        inner = text[marks[0] + 1: marks[-1]]
        # a short introduction ("'ala al-minbar, qala: sami'tu rasul Allah ...
        # yaqulu:") stays outside the matn; narrative before the quote
        # ("dakhala 'alayya rasul Allah dhata yawm fa-qala:") is part of it
        if before <= 2 and len(fold(inner)) >= 25 and not starts_with_isnad(inner):
            a, b = marks[0] + 1, marks[-1]
    span = text[a:b]
    lead = len(span) - len(span.lstrip(' :،,.؛"“”«»‏'))
    trail = len(span) - len(span.rstrip(' :،,.؛"“”«»‏'))
    a, b = a + lead, b - trail
    if a >= b:
        return Matn("", -1, -1, "isnad_only")
    return Matn(text[a:b], a, b, None)


def extract_matn(text_ar: str | None, names: Iterable[str] | None = None) -> str:
    """Best-effort matn of an Arabic report (unfolded, for display); "" when
    the report has no wording of its own (see `split_matn` for the reason)."""
    return split_matn(text_ar, names).matn


# --- matching ---------------------------------------------------------------

_AYA_REF = re.compile(r"سوره(?: [^\s\d]+){1,4}? ايه \d+(?: \d+)*")
_DIGITS = re.compile(r"(?<!\S)\d+(?!\S)")
_SPACES = re.compile(r"\s+")


def fold_matn(text: str | None) -> str:
    """Folded text for matching: editorial "سورة X آية N" references, the
    "0 ... 0" reading markers and footnote digits are dropped (they are not
    part of the transmitted words)."""
    f = _AYA_REF.sub(" ", fold(text))
    f = _DIGITS.sub(" ", f)
    return _SPACES.sub(" ", f).strip()


def words(text: str) -> list[str]:
    return [w for w in fold_matn(text).split() if w]


def shingles(text: str, k: int = 3) -> set[tuple[str, ...]]:
    """k-word shingles over folded text, skipping shingles made only of
    function words (they match everywhere)."""
    w = words(text)
    if len(w) < k:
        return {tuple(w)} if w else set()
    out = set()
    for i in range(len(w) - k + 1):
        sh = tuple(w[i : i + k])
        if all(t in _STOP for t in sh):
            continue
        out.add(sh)
    return out


def containment(a: set, b: set) -> float:
    """Share of the smaller set that appears in the larger one."""
    if not a or not b:
        return 0.0
    small, large = (a, b) if len(a) <= len(b) else (b, a)
    return len(small & large) / len(small)


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)
