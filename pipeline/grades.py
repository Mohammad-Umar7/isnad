"""Map a critic's verbal judgement onto Ibn Hajar's twelve ranks.

Ibn Hajar al-Asqalani (d. 852 AH) opens his *Taqrib al-Tahdhib* by defining
twelve ranks (maratib) for the narrators he describes. We use his scale as the
common ordinal because it is the source of most grades in AR-Sanad and because
it is published, not invented here:

  1  Companions                          sahabi
  2  emphasised praise                   thiqa thiqa, thiqa hafiz, thiqa thabt
  3  reliable                            thiqa, mutqin, thabt, 'adl
  4  truthful, slightly below rank 3     saduq, la ba'sa bihi
  5  truthful with a weakness            saduq yahim, saduq yukhti', lahu awham,
                                         saduq + ikhtalata / taghayyara / bid'a
  6  acceptable when corroborated        maqbul (else layyin al-hadith)
  7  concealed (more than one narrated from him, not declared reliable)  mastur
  8  weak                                da'if
  9  unknown (only one narrated from him) majhul
  10 abandoned                           matruk, wahi al-hadith, saqit
  11 accused of lying                    muttaham bil-kadhib
  12 liar / forger                       kadhdhab, wadda'

How a text is read (see tests/test_narr_grades.py for the cases):

* The text is split into clauses (at commas, full stops and before "wa-qala",
  "wa-qila" ...). A clause is the critic's OWN words, a QUOTATION of another
  critic ("qala Abu Hatim: ...", "wathaqahu Ibn Ma'in", "da''afuhu"), or a
  HEDGE ("qila", "yuqalu"). A quotation runs on until "qultu" or the next
  attribution, as in the Arabic.
* Refuted statements ("lam yusib man da''afahu", "bila hujja", "aghraba",
  "la 'ibrata", "lam yathbut anna") and counterfactuals ("lawla ...") are
  masked before anything is matched. Negations ("ghayr thiqa", "laysa bi-
  thiqa", "la yuktabu hadithuhu", "lam yakun yakdhibu") are matched as such
  and can never read as praise.
* The critic's own verdict decides. "Saduq" with any weakness in the same
  text (yahim, lahu awham, ikhtalata, taghayyara, su' al-hifz, a bid'a ...)
  is rank 5, whatever the punctuation. Titles (al-hafiz, imam, ahad al-a'lam,
  shaykh al-islam) count as rank-2 praise only when nothing else is said.
* Without an own verdict, quotations decide. If quoted critics disagree
  (praise and criticism), the grade is MIXED: rank None, rank_min/rank_max,
  label "critics disagree". Otherwise the rank is the quoted one and
  `quoted` names the critics, so the rank is never presented as the
  compiler's own verdict.
* Lying and forgery win: an own "kadhdhab"/"wadda'"/"muttaham" or a
  consensus ("kadhdhabuhu", "ittafaqu 'ala takdhibihi") sets rank 12/11
  outright; a single critic's charge is rank 11, or MIXED when the compiler
  or another critic praises him.
* Rank 1 needs the text (or, for descriptive entries, the narrator's tabaqa
  and the other critic's text, passed as `context`) to affirm companionship.
  "La tathbutu lahu suhba", "wahima man dhakarahu fi al-sahaba", "min kibar
  al-tabi'in", "mukhadram" deny it; "mukhtalaf fi suhbatihi", "yuqalu lahu
  suhba" make it disputed (`disputed_companion`; label "Companion
  (disputed)" when no other verdict is given).

When nothing matches, the rank is None and ISNAD shows the Arabic alone.
Nothing in ISNAD turns these ranks into a verdict on a report; see
docs/METHODOLOGY.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

RANK_LABELS = {
    1: ("Companion", "صحابي"),
    2: ("Highest reliability", "ثقة ثبت / حافظ"),
    3: ("Reliable", "ثقة"),
    4: ("Truthful", "صدوق"),
    5: ("Truthful, with errors", "صدوق يهم"),
    6: ("Acceptable if corroborated", "مقبول"),
    7: ("Status concealed", "مستور"),
    8: ("Weak", "ضعيف"),
    9: ("Unknown", "مجهول"),
    10: ("Abandoned", "متروك"),
    11: ("Accused of lying", "متهم بالكذب"),
    12: ("Liar / forger", "كذاب"),
}
MIXED_LABEL = "critics disagree"
DISPUTED_COMPANION_LABEL = "Companion (disputed)"

_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
_LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})


def _fold_keep_punct(s: str) -> str:
    s = _DIACRITICS.sub("", s).translate(_LETTERS)
    return re.sub(r"\s+", " ", s).strip()


def _norm(s: str) -> str:
    """Fold diacritics and letter variants, drop punctuation, collapse spaces."""
    s = _fold_keep_punct(s)
    s = re.sub(r"[^\w\s]|_", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# --------------------------------------------------------------- clauses
_CLAUSE_SPLIT = re.compile(
    r"\s*[،,.;؛]+\s*"
    r"|\s+(?=و(?:قال|قيل|يقال|ضعفه|وثقه|لينه|كذبه|تركه|اتهمه|ذكره|رماه|نسبه|الاولي|اغرب|افرط|عن)\s)"
    r"|\s+(?=(?:قال|قلت|وقيل|ويقال|لكن|لكنه)\s)"
)
_STARTERS = (r"قال|قيل|يقال|ضعفه|ضعفوه|وثقه|وثقوه|لينه|كذبه|كذبوه|تركه|تركوه|اتهمه|ذكره|رماه|نسبه|الاولي|اغرب|افرط|"
             r"عن|هو|قد|لكن|ليس|لم|لا|كان|ثم|بل|هذا|الصحيح|الصواب|الاول|وهم|اخطا|زعم|في|له|لها|قلت|اورده|حكي|"
             r"حديثه|روايته|ذكر|ذكرها|عده|عدوه|اختلف|اتفقوا|تكلم|تكلموا|غمزه|جرحه|انكر|لولا")
# a leading conjunction (wa-, fa-, thumma, lakin ...) is dropped only before a word that can open a clause,
# so "wathaqahu" never loses its first letter
_LEAD = re.compile(r"^(?:(?:و|ف)(?=(?:" + _STARTERS + r")\b)|(?:ثم|لكن|لكنه|وقد|قد|بل) )+")
_REBUT = re.compile(r"^(?:وهم|وهو وهم|هذا وهم|والصواب|الصواب|والصحيح|الصحيح|والاول|الاول اصح|بل)\b")
_ATTR = re.compile(
    r"^(?:قال|ذكره|ذكرها|عده|عدوه|وثقه|ضعفه|لينه|كذبه|تركه|اتهمه|رماه|نسبه|وهاه|جرحه|غمزه|حسنه|حسن له|صححه|اورده|ذكر|حكي|حكى|"
    r"سيل|سال|عن|روي عن|تكلم فيه|اختلف فيه|اختلف قول|غلطه|انكر عليه|طعن فيه)\b"
)
_GROUP = re.compile(r"^(?:وثقوه|ضعفوه|تركوه|كذبوه|اتهموه|لينوه|تكلموا فيه|اتفقوا|اتفق|اجمعوا|قالوا|رموه)\b")
_HEDGE = re.compile(r"^(?:قيل|يقال|زعم|زعموا|يروي)\b")
# an elliptical clause that opens with a critic's name ("wa-Ibn Hibban fi thiqat al-tabi'in") is his
_CRITIC_START = re.compile(
    r"^و?(?:ابن حبان|ابن سعد|العجلي|البخاري|ابن معين|احمد|ابو حاتم|ابو زرعه|النسايي|الدارقطني|ابن عدي|ابو داود|"
    r"الترمذي|ابن المديني|البغوي|ابن منده|ابو نعيم|ابن عبد البر|ابن خزيمه|الحاكم|يعقوب بن سفيان|ابن ابي حاتم|"
    r"الازدي|الساجي|العقيلي|ابن شاهين|ابن نمير|ابن خراش|دحيم|الجوزجاني|ابن قانع|الخطيب|ابو عمر)\b")
_OWN = re.compile(r"^قلت\b")


@dataclass
class _Clause:
    kind: str  # own | attr | group | hedge
    text: str  # normalised, masks applied
    critic: str | None = None
    full: str = ""  # normalised, before masking (companionship doubts can sit in masked phrases)


def _critic_name(raw_clause: str) -> str | None:
    m = re.search(r"قال\s+([^:]+?)\s*:", raw_clause)
    if m:
        return _norm(m.group(1))
    m = re.match(r"^(?:و)?(?:وثقه|ضعفه|لينه|كذبه|تركه|اتهمه|رماه|ذكره|وهاه|جرحه|غمزه|نسبه)\s+(.+)$", _norm(raw_clause))
    if m:
        name: list[str] = []
        for tok in m.group(1).split():
            if tok.startswith("بال") or tok in ("الي", "في", "علي", "عن", "انه", "بانه") or len(name) == 3:
                break
            name.append(tok)
        return " ".join(name) or None
    return None


def _clauses(raw: str) -> list[_Clause]:
    text = _fold_keep_punct(raw)
    parts = [p for p in _CLAUSE_SPLIT.split(text) if p and p.strip()]
    out: list[_Clause] = []
    quoting: str | None = None
    for p in parts:
        n = _LEAD.sub("", _norm(p)).strip()
        if not n:
            continue
        if _OWN.match(n):
            quoting = None
            out.append(_Clause("own", _mask(n[3:].strip()), full=n))
            continue
        if _REBUT.match(n):  # "fa-wahima", "wa-l-sawab ...": the compiler answering a quotation
            quoting = None
            out.append(_Clause("own", _mask(n), full=n))
            continue
        if _GROUP.match(n):
            quoting = None
            out.append(_Clause("group", _mask(n), "group", full=n))
            continue
        if _HEDGE.match(n):
            out.append(_Clause("hedge", _mask(n), full=n))
            continue
        if _ATTR.match(n) or re.search(r"\bقال\s+\S+", n[:25]):
            critic = _critic_name(p) or "?"
            quoting = critic if n.startswith("قال") else None
            out.append(_Clause("attr", _mask(n), critic, full=n))
            continue
        if quoting:
            out.append(_Clause("attr", _mask(n), quoting, full=n))
            continue
        if _CRITIC_START.match(n):
            out.append(_Clause("attr", _mask(n), " ".join(n.lstrip("و").split()[:2]), full=n))
            continue
        out.append(_Clause("own", _mask(n), full=n))
    return out


# --------------------------------------------------------------- masking
# Refutations: the clause from the keyword on says nothing about the narrator.
_REFUTE_FWD = re.compile(
    r"(?:لم يصب|اخطا \S+(?: \S+)? في (?:تضعيفه|تليينه|تجريحه)|اخطا من (?:ضعفه|تكلم فيه)|"
    r"افرط .{0,25}(?:تضعيفه|تجريحه|فيه)|اغرب|افحش|فلا عبره|لا عبره|لا يلتفت|لم يثبت ان|لا يضره|تحامل)\b.*$")
# Refutations that look back to the criticism they cancel ("da''afahu al-Azdi bila hujja").
_REFUTE_BACK = re.compile(
    r"(?:(?:تكلم|تكلموا|تلكم|ضعفه|ضعفوه|لينه|غمزه|جرحه|طعن|قال)\b[^،]*?)?(?:بلا حجه|بغير حجه|من لا يعلم|بلا مستند|بلا دليل)"
)
_B = r"(?:^|(?<=\s))[وف]?"  # word start, allowing an attached wa-/fa-
# what a narrator's enemies said of him is not a critic's charge ("fa-kana a'da'uhu yarmunahu bi-l-kadhib")
_ENEMIES = re.compile(r"(?:كان )?اعداوه[^،]*$")
# "kadhdhabahu al-Sha'bi fi ra'yihi": called a liar about his opinions, not his hadith
_OPINION_LIE = re.compile(r"كذبه [^ ]+(?: [^ ]+)? في رايه")
_COUNTERFACTUAL = re.compile(_B + r"لولا\b.*$")
# Negated criticism is not criticism ("lam yakun yakdhibu", "laysa bi-matruk").
_NEG_CRIT = re.compile(_B + r"(?:لم يكن يكذب|لا يكذب|ما كان يكذب|لم يكذب|لا يتهم|لم يتهم|ليس بمتروك|لم يترك|ليس بضعيف|"
                       r"ليس بمجهول|لا يترك|لم يثبت تكذيبه|لا يثبت تكذيبه|لم يصح تكذيبه)\b")
# Praise for another field ("thabt fi al-qira'a", "imam fi al-maghazi") is not a hadith verdict.
_OTHER_FIELD = re.compile(r"\b(?:ثبت|ثقه|امام|حجه|حافظ|راس|عالم|اماما|راسا)\s+في\s+(?:القراءه|القراءات|الحروف|"
                          r"المغازي|التفسير|الفقه|العربيه|النحو|اللغه|السير|الاخبار|الادب|الشعر|الانساب)\b")
# Remarks on the chain that reports his companionship ("al-isnad ilayhi bi-dhalika wahin") are not about him.
_CHAIN_REMARK = re.compile(r"(?:الا ان )?(?:الاسناد|اسناده|الطريق) (?:اليه|بذلك|بها)\b.*$|لم يصح الاسناد اليه.*$")


def _mask(n: str) -> str:
    n = _REFUTE_BACK.sub(" ", n)
    n = _REFUTE_FWD.sub(" ", n)
    n = _COUNTERFACTUAL.sub(" ", n)
    n = _NEG_CRIT.sub(" ", n)
    n = _OTHER_FIELD.sub(" ", n)
    n = _CHAIN_REMARK.sub(" ", n)
    n = _ENEMIES.sub(" ", n)
    n = _OPINION_LIE.sub(" ", n)
    return re.sub(r"\s+", " ", n).strip()


# --------------------------------------------------------------- clause ranks
_P = lambda *alts: re.compile("|".join(alts))  # noqa: E731

_LIAR_OWN = _P(r"\bكذاب\b", r"\bكذوب\b", r"\bوضاع\b", r"يضع الحديث", r"\bدجال\b", r"يختلق")
_LIAR_GROUP = _P(r"\bكذبوه\b", r"(?:اتفقوا|اتفق النقاد|اجمعوا|اتفق الايمه) علي تكذيبه", r"رموه بالكذب", r"رموه بالوضع")
_ACCUSED = _P(r"متهم بالكذب", r"متهم بالوضع", r"اتهم بالكذب", r"اتهم بالوضع", r"رمي بالكذب", r"رمي بالوضع",
              r"رماه [^ ]+(?: [^ ]+)? بالكذب", r"نسبه .{0,30}الي الوضع", r"\bكذبه\b", r"\bيكذب\b", r"\bتكذيبه\b",
              r"بالوضع")
_DOCTRINE = r"(?:بالتشيع|بالقدر|بالارجاء|بالرفض|بالنصب|بالاعتزال|بالتجهم|برأي|براي|بالبدعه|بالخروج)"
_MUTTAHAM = re.compile(r"\b(?:متهم|اتهم|اتهمه|اتهموه)\b(?! " + _DOCTRINE + r")")

# negations of praise -> criticism (matched, then masked so "thiqa" inside them is not praise)
_NEGATED = [
    (10, re.compile(_B + r"(?:غير|ليس|لا) ?ب?ثقه\b")),
    (10, re.compile(_B + r"لا يكتب حديثه\b")),
    (8, re.compile(_B + r"(?:غير|ليس|لا) ?ب?حجه\b")),
    (8, re.compile(_B + r"لا يحتج (?:به|بحديثه)\b")),
]

_R10 = _P(r"متروك", r"\bتركوه\b", r"ترك حديثه", r"سقط حديثه", r"الاولي تركه", r"\bواهي\b", r"\bواه\b", r"\bساقط\b", r"\bهالك\b",
          r"منكر الحديث", r"ذاهب الحديث", r"ضعيف جدا", r"ليس بشيء البته", r"لا شيء")
_R2 = _P(r"ثقه ثقه", r"ثقه ثبت", r"ثقه حافظ", r"ثقه حجه", r"ثقه متقن", r"ثقه .{0,20}\bامام\b", r"حافظ حجه",
         r"حافظ ثبت", r"ثبت حجه", r"حجه ثبت", r"امام حجه", r"الامام الحجه", r"امير المومنين في الحديث",
         r"احد الاثبات", r"\bالاثبات\b", r"متفق علي (?:جلالته|اتقانه|ثقته|امامته)", r"\bاتقانه\b",
         r"راس المتقنين", r"كبير المتثبتين", r"من الحفاظ المتقنين", r"ما رايت (?:احفظ|اتقن|اثبت|مثله)",
         r"امام اهل زمانه", r"احد ايمه (?:الجرح|الحديث)", r"ثقه مامون حافظ",
         r"\bامام\b.{0,15}\b(?:ثقه|ثبت|حجه)\b", r"\b(?:ثبت|حجه)\b.{0,15}\bامام\b")
_SADUQ = re.compile(_B + r"(?:صدوق|صدوقا|صدوقه)\b")
_R3 = _P(r"\bثقه\b", r"\bثبت\b", r"\bثبتا\b", r"\bمتقن\b", r"\bحجه\b", r"^عدل\b", r"\bوثقوه\b",
         r"وثقه (?:الجمهور|جماعه|غير واحد|الناس|الايمه|الاكثر)", r"\bمن الثقات\b", r"الايمه الثقات",
         r"ثقات العلماء", r"من ثقات", r"العباد الثقات", r"ثقات التابعين", r"التابعين الثقات", r"مجمع علي ثقته",
         r"\bمامون\b", r"\bمتثبت", r"\bمتقنا\b")
_R6_BEFORE_4 = _P(r"وثقه ابن حبان", r"ذكره ابن حبان في (?:الثقات|ثقاته)", r"ذكره في الثقات", r"وثقه العجلي",
                  r"في ثقات التابعين$")
_R4 = _P(r"لا باس به", r"ليس به باس", r"لا باس بحديثه", r"محله الصدق", r"صالح الحديث", r"حسن الحديث",
         r"جيد الحديث", r"\bوثقه\s+\S+", r"مقارب الحديث",
         # "salih" is a grade only standing alone ("qala al-Nasa'i: salih"); elsewhere it is a name (Salih Jazara)
         r"^صالح$", r"^قال [^ ]+(?: [^ ]+){0,3} صالح$", r"^(?:و)?صدقه (?:ابو|ابن|احمد|النسايي|يحيي|الجمهور)\b",
         r"\bوصدقه$")
_R5_ALONE = _P(r"\bصويلح\b")
_R8 = _P(_B + r"ضعيف\b", r"\bضعيفه\b", r"\bضعفوه\b", r"\bضعف\b", r"\bضعفه\b", r"ليس بحجه", r"ليس بشيء",
         r"سيء الحفظ", r"سيي الحفظ", r"سييء الحفظ", r"ردي الحفظ", r"رديء الحفظ", r"فيه نظر", r"لم يصح حديثه",
         r"صاحب مناكير", r"\bمنكر\b", r"مضطرب الحديث", r"يسرق الحديث")
_R7 = _P(r"مستور", r"مجهول الحال", r"لا يعرف حاله", r"لا يعرف حالها", r"لا تعرف حالها")
_R6 = _P(_B + r"مقبول\b", _B + r"مقبوله\b", r"(?:يتكلمون|تكلموا|تكلم) في حفظه", r"لين الحديث", r"فيه لين", r"\bلين\b", r"\bلينه\b", r"\bلينوه\b",
         r"ليس بالقوي", r"ليس بقوي", r"ليس بذاك", r"ليس بالمتين", r"ليس بالثبت", r"ليس بالحافظ", r"ليس بالمتقن",
         r"يكتب حديثه", r"\bوثق\b", r"\bوثقت\b", r"^شيخ$", r"^قال .{2,30} شيخ$", r"شيخ مقبول")
# Abu Hatim's "shaykh salih" and "salih" + reservation sit below saduq
_R6_SALIH = _P(r"^(?:قال [^ ]+(?: [^ ]+){0,3} )?شيخ صالح\b",
               r"^(?:قال [^ ]+(?: [^ ]+){0,3} )?صالح (?:له مناكير|انكر|في حديثه|يكتب)")
_R9 = _P(_B + r"مجهول\b", _B + r"مجهوله\b", r"لا يعرف", r"لا تعرف", r"لا اعرفه", r"\bيجهل\b", r"\bنكره\b", r"جهاله",
         r"لا يدري من هو", r"لا يدرى من هو")
_TITLE = _P(r"\b(?:الامام|امام|اماما|الحافظ|حافظ|حافظا|احد الاعلام|احد الحفاظ|احد الايمه|من الايمه|شيخ الاسلام)\b")
# weakness words that turn "saduq" into rank 5 (Ibn Hajar's own definition of the fifth rank)
_WEAK_QUAL = _P(r"يهم", r"\bوهم\b", r"يخطي", r"يخطئ", r"اخطا", r"اوهام", r"سيء الحفظ", r"سيي الحفظ", r"تغير",
                r"اختلط", r"خلط", r"\bمخلط\b", r"يغلط", r"\bغلط\b", r"ضعيف الحفظ", r"لين", r"رمي ب", r"تكلم فيه",
                r"تكلموا فيه", r"يدلس", r"تدليس", r"مدلس", r"يرسل", r"يتشيع", r"شيعي", r"\bقدري\b", r"\bمرجي",
                r"ناصبي", r"رافضي", r"كثير الخطا", r"مناكير", r"يغرب", r"غرايب", r"\bربما\b", r"يقلب", r"يلقن",
                r"تلقن", r"اضطراب", r"مضطرب", r"غفله", r"ليس بالقوي", r"ليس بالمتين", r"فيه نظر", r"\bضعف",
                r"يتلقن", r"عمي", r"كبر فصار")


def _clause_rank(c: str) -> int | str | None:
    """Rank of one masked clause; 'T' for a bare title of praise."""
    if not c:
        return None
    if _LIAR_OWN.search(c):
        return 12
    if _ACCUSED.search(c) or _MUTTAHAM.search(c):
        return 11
    for rank, rx in _NEGATED:
        if rx.search(c):
            return rank
    if _R10.search(c):
        return 10
    if _SADUQ.search(c):
        return 5 if _WEAK_QUAL.search(c) else 4
    if _R2.search(c):
        return 2
    if _R5_ALONE.search(c):
        return 5
    if _R6_BEFORE_4.search(c):
        return 6
    if _R3.search(c):
        return 3
    if _R4.search(c):
        return 4
    if re.search(r"يكتب حديثه (?:و)?لا يحتج به", c):
        return 6
    if _R8.search(c):
        return 8
    if _R7.search(c) or c.startswith("شيخ مستور"):
        return 7
    if _R6.search(c) or _R6_SALIH.search(c):
        return 6
    if _R9.search(c):
        return 9
    if _TITLE.search(c):
        # "hafiz lahu awham": a title qualified by a weakness is rank 5, not praise
        return 5 if _WEAK_QUAL.search(c) else "T"
    if re.search(r"\bموثق\b", c):
        return 4
    return None


# --------------------------------------------------------------- companions
_AFFIRM = _P(
    r"^(?:ال)?صحابي", r"^(?:ال)?صحابيه", r"\bصحابي\b", r"\bصحابيه\b", r"\bله صحبه\b", r"\bلها صحبه\b",
    r"له ولابيه صحبه", r"له ولابويه صحبه", r"لهما صحبه", r"له ولابيه ولجده صحبه", r"ام المومنين", r"احد العشره",
    r"العشره المبشره", r"المشهود لهم بالجنه", r"من السابقين", r"السابقين الاولين", r"شهد بدرا", r"\bبدري\b",
    r"شهد احدا", r"شهوده بدرا", r"بيعه الرضوان", r"تحت الشجره", r"اصحاب الشجره", r"شهد الحديبيه",
    r"من المهاجرات", r"من المهاجرين", r"هاجر الهجرتين", r"مسلمه الفتح", r"من الطلقاء", r"من المولفه",
    r"\bاسلم (?:يوم|عام|قبل|بعد|زمن|ليله|في)\b", r"\bاسلامه\b", r"\bوصحب\b", r"صحب (?:النبي|رسول الله)",
    r"من (?:فضلاء|كبار|صغار|اعيان|علماء|نجباء|مشاهير|اواسط) الصحابه", r"المكثرين من الصحابه", r"حافظ الصحابه", r"احد النقباء",
    r"سبط رسول الله", r"بنت رسول الله", r"ربيبه (?:النبي|رسول الله)", r"ابن عم (?:رسول الله|النبي)",
    r"\bعم (?:رسول الله|النبي)", r"مولي (?:رسول الله|النبي)", r"خادم (?:رسول الله|النبي)",
    r"شاعر (?:رسول الله|النبي)", r"خليفه رسول الله", r"اول مولود في الاسلام", r"\bله رويه\b", r"\bلها رويه\b",
    r"\bرا[يى] النبي\b", r"له وفاده", r"وفد علي النبي", r"وافد علي النبي", r"\bالصحابي\b", r"ولد علي عهد النبي",
    r"ولد في (?:حياه|عهد) النبي", r"والراجح ثبوتها", r"معدود في الصحابه", r"^من الصحابه$", r"عد في الصحابه",
    r"\bصحب النبي\b", r"من (?:قدماء|قدما) الصحابه", r"^الصحابه$", r"الصحابيات", r"^ل\S+ صحبه$",
)
_NEGATE = _P(
    r"لا تثبت (?:له )?صحبه", r"لا تثبت صحبته", r"لا تصح (?:له )?صحبه", r"لا تصح صحبته", r"لم تثبت (?:له )?صحبه",
    r"لم تثبت صحبته", r"ليست له صحبه", r"ليس له صحبه", r"لا صحبه له", r"وهم من (?:ذكره|عده|قال|زعم|ذكر|اثبت|جعله)",
    r"\bفوهم\b", r"^وهم$", r"^(?:وهو|هذا) وهم\b", r"والصواب ان (?:الصحبه|الرويه)", r"وانما الصحبه", r"\bالصحبه لابيه\b", r"الصحبه لابنه",
    r"والصحيح انه (?:تابعي|مخضرم|من الثانيه)", r"من كبار التابعين", r"تابعي كبير", r"^تابعي\b", r"\bمخضرم\b",
    r"فاتته الصحبه", r"لقيت \S+ صحابي", r"ابناء \S* ?الصحابه", r"بعد الصحابه", r"اقاويل الصحابه",
    r"(?:رويه|صحبه) ولا تثبت\b", r"لم يثبت له صحبه", r"يرسل عن الصحابه", r"روايته عن الصحابه", r"والظاهر ارساله",
    r"اولاد \S* ?الصحابه",
)
_DOUBT = _P(
    r"مختلف في صحبته", r"اختلف في صحبته", r"(?:يقال|قيل)(?: ان)? ?(?:له|لها|لهما) (?:صحبه|رويه)",
    r"يقال انه صحابي", r"ذكره [^ ]+(?: [^ ]+)? في الصحابه", r"اورده [^ ]+(?: [^ ]+)?(?: [^ ]+)? في الصحابه",
    r"مذكور في الصحابه", r"معدود في الصحابه", r"\bان ثبت\b", r"فعلي هذا فله صحبه", r"في صحبته نظر", r"اثبتها",
    r"\bلا صحبه له\b", r"(?:الاسناد|اسناده|الطريق) (?:اليه|بذلك|بها)\b", r"لم يصح الاسناد اليه",
    r"(?:عده|عدوه|ذكره|ذكرها|اورده)[^،]* في (?:ثقات )?(?:كبار )?التابعين", r"^في (?:ثقات )?(?:كبار )?التابعين", r"ذكر في الصحابه", r"(?:عده|عدوه|ذكره|ذكرها|اورده)[^،]* في الصحابه",
)


def _companion(clauses: list[_Clause]) -> tuple[str | None, bool]:
    """('affirmed' | 'disputed' | 'negated' | None, any_doubt)."""
    own_aff = own_neg = other_aff = other_neg = doubt = False
    for c in clauses:
        t = c.text
        neg, dbt = bool(_NEGATE.search(t)), bool(_DOUBT.search(c.full or t))
        aff = bool(_AFFIRM.search(t)) and not neg  # "laqitu mi'at sahabi" names Companions; he is not one
        if c.kind == "own":
            own_neg |= neg
            own_aff |= aff and not dbt
            doubt |= dbt
        elif c.kind == "hedge":
            doubt |= aff or dbt or neg
        else:
            other_aff |= aff
            other_neg |= neg
            doubt |= dbt
    if own_neg:
        return "negated", doubt or own_aff or other_aff, False
    if own_aff:
        return ("disputed", True, True) if (other_neg or doubt) else ("affirmed", False, True)
    if other_aff and not other_neg and not doubt:
        return "affirmed", False, False
    if other_aff or doubt:
        return "disputed", True, False
    if other_neg:
        return "negated", False, False
    return None, False, False


def companion_status(text: str | None) -> str | None:
    """'affirmed', 'disputed', 'negated' or None for any grade/tabaqa text."""
    if not text or text.strip() in ("", "-"):
        return None
    return _companion(_clauses(text))[0]


# --------------------------------------------------------------- Grade
@dataclass(frozen=True)
class Grade:
    raw: str
    rank: int | None
    disputed_companion: bool = False
    mixed: bool = False  # quoted critics disagree; rank is None
    contested: bool = False  # own verdict given, but a quoted critic says the opposite
    rank_min: int | None = None
    rank_max: int | None = None
    quoted: tuple[str, ...] = field(default_factory=tuple)  # critics whose words carry the rank
    verdict: str = "none"  # own | quoted | mixed | companion | none

    @property
    def label(self) -> str | None:
        if self.mixed:
            return MIXED_LABEL
        if self.rank == 1 and self.disputed_companion:
            return DISPUTED_COMPANION_LABEL
        return RANK_LABELS[self.rank][0] if self.rank else None


_POS = range(2, 6)
_NEGR = range(8, 13)


def _verdict_of(ranks: list[int | str], quoted: list[tuple[int, str, str]], clauses: list[_Clause]) -> int:
    """One critic's verdict from his clauses in order: the first rank, with saduq + any weakness -> 5 and
    thiqa + a title of praise -> 2."""
    own_ranks = [r for r in ranks if r != "T"]
    base = own_ranks[0]
    q_ranks = [r for r, _, _ in quoted]
    later_severe = [r for r in own_ranks[1:] if r >= 10]
    if base in _POS and later_severe:
        return max(later_severe)  # "kana saduqan ... fa-saqata hadithuhu": the conclusion decides
    if base == 4:
        weak_own = any(r in _NEGR or r in (5, 6) for r in own_ranks[1:])
        weak_quoted = any(r in _NEGR or r == 6 for r in q_ranks)
        weak_word = any(_WEAK_QUAL.search(c.text) for c in clauses if c.kind in ("own", "attr", "group")
                        and not (_NEGATE.search(c.text) or _DOUBT.search(c.text)))
        if weak_own or weak_quoted or weak_word:
            return 5
    elif base == 3 and "T" in ranks and not any(r >= 5 for r in own_ranks):
        return 2  # "thiqa, imam" / "thiqa, al-hafiz"
    return base


def map_grade(raw: str | None, context: Iterable[str | None] = (), tabaqa: int | None = None,
              context_overrides: bool = False) -> Grade | None:
    """'صدوق يهم' -> Grade(rank=5). Returns None for an empty/'-' cell.

    `context`: other texts about the same narrator (his tabaqa line, the other
    critic's grade). If they affirm companionship and this text gives no
    verdict of its own ("khalifat rasul Allah", "amir al-mu'minin"), the rank
    is Companion. With `context_overrides` (used for al-Dhahabi's column when
    Ibn Hajar's own text calls the man a Companion) words of praise in this
    text ("kana hafizan mutathabbitan") also give way to Companion.
    `tabaqa`: Ibn Hajar's generation number, if known; a "Companion" reading
    of a narrator placed in the third generation or later is treated as
    disputed."""
    if raw is None:
        return None
    raw = raw.strip()
    if raw in ("", "-", ".", "-."):
        return None
    clauses = _clauses(raw)
    comp, doubt, own_aff = _companion(clauses)
    ctx_comp = None
    if comp is None:
        stats = [companion_status(c) for c in context if c]
        if "affirmed" in stats and "negated" not in stats:
            ctx_comp = "disputed" if "disputed" in stats else "affirmed"
        elif "disputed" in stats and "negated" not in stats:
            ctx_comp = "disputed"

    # ------------------------------------------------------ verdicts
    own: list[int | str] = []
    quoted: list[tuple[int, str, str]] = []  # (rank, critic, kind)
    for c in clauses:
        if c.kind == "hedge":
            continue
        r = _clause_rank(c.text)
        if r is None:
            continue
        if c.kind == "own":
            own.append(r)
        else:
            quoted.append((r if r != "T" else 2, c.critic or "?", c.kind))

    own_ranks = [r for r in own if r != "T"]
    titles = [r for r in own if r == "T"]
    q_ranks = [r for r, _, _ in quoted]

    rank: int | None = None
    mixed = contested = False
    rmin = rmax = None
    verdict = "none"
    critics: tuple[str, ...] = ()

    liar_consensus = any(_LIAR_GROUP.search(c.text) for c in clauses if c.kind != "hedge")
    own_liar = [r for r in own_ranks if r in (11, 12)]
    # a quoted charge of lying or forgery
    q_liar = [r for r, _, _ in quoted if r in (11, 12)]
    if own_liar or liar_consensus:
        rank = 12 if (12 in own_liar or liar_consensus) else 11
        verdict = "own" if own_liar else "quoted"
        if not own_liar:
            critics = ("group",)
    elif own_ranks:
        base = _verdict_of(own, quoted, clauses)
        rank, verdict = base, "own"
        opposite = (rank in _POS and any(r in _NEGR for r in q_ranks)) or (
            rank in _NEGR and any(r in _POS for r in q_ranks))
        if q_liar and 2 <= rank <= 7:
            # a critic's charge of lying against the compiler's own better verdict
            mixed, rank, verdict = True, None, "mixed"
            rmin, rmax = base, max(q_liar)
        elif q_liar and rank in _NEGR:
            rank = max(rank, max(q_liar))  # "matruk, kadhdhabahu Ibn Ma'in": the charge of lying wins
            contested = False
        else:
            contested = opposite
    elif titles and not any(isinstance(r, int) and r >= 6 for r in q_ranks):
        rank, verdict = 2, "own"
    elif quoted:
        by_critic: dict[str, list] = {}
        for r, cr, k in quoted:
            by_critic.setdefault(cr if k != "group" else "group", []).append(r)
        verdicts = {cr: _verdict_of(rs, [], []) if rs[0] != "T" else 2 for cr, rs in by_critic.items()}
        vals = list(verdicts.values())
        pos = [r for r in vals if r in _POS]
        neg = [r for r in vals if r in _NEGR]
        if pos and neg:
            # different critics disagree: no single rank
            mixed, verdict = True, "mixed"
            rmin, rmax = min(pos + neg), max(pos + neg)
        else:
            decisive = pos or neg
            rank = decisive[0] if decisive else vals[0]
            if neg:
                rank = max(neg)  # several critics weaken him: the most severe charge stands
            verdict = "quoted"
            critics = tuple(verdicts)

    # ------------------------------------------------------ companionship
    disputed = False
    if comp == "affirmed" and (tabaqa is None or tabaqa < 3):
        rank, verdict, mixed, contested, rmin, rmax, critics = 1, "companion", False, False, None, None, ()
    elif comp in ("affirmed", "disputed"):
        # a doubted companionship, or a "Companion" reading of a narrator Ibn Hajar puts in a later generation.
        # If the critic himself affirms it ("lahu suhba, wa-qila: mukhadram"), "Companion (disputed)";
        # if he only reports it beside his own verdict ("thiqa, wa-qila: lahu suhba"), his verdict stays.
        disputed = True
        if (own_aff and comp == "disputed") or not (verdict == "own" and rank is not None):
            rank, verdict, mixed, contested, rmin, rmax, critics = 1, "companion", False, False, None, None, ()
    elif comp == "negated":
        disputed = doubt
    elif ctx_comp and not mixed and (rank is None or (context_overrides and rank not in _NEGR)):
        # a Companion's entry that only describes him ("khalifat rasul Allah", "amir al-mu'minin",
        # "kana hafizan mutathabbitan"): his rank is Companion, not a critic's grade
        rank, verdict, contested, critics = 1, "companion", False, ()
        disputed = ctx_comp == "disputed"
    elif ctx_comp and rank is not None:
        disputed = True  # graded as an ordinary narrator although his tabaqa / the other critic calls him a Companion

    return Grade(raw, rank, disputed_companion=disputed, mixed=mixed, contested=contested, rank_min=rmin,
                 rank_max=rmax, quoted=critics if verdict == "quoted" else (), verdict=verdict)


# --------------------------------------------------------------- tabaqa
_ORDINALS = [
    ("الثانيه عشره", 12),
    ("الحاديه عشره", 11),
    ("العاشره", 10),
    ("التاسعه", 9),
    ("الثامنه", 8),
    ("السابعه", 7),
    ("السادسه", 6),
    ("الخامسه", 5),
    ("الرابعه", 4),
    ("الثالثه", 3),
    ("الثانيه", 2),
    ("الاولي", 1),
]


def parse_tabaqa(raw: str | None) -> int | None:
    """Ibn Hajar's generation ('min al-sadisa' -> 6; a Companion -> 1).

    An ordinal wins over any mention of companionship ("maqbul min al-thaniya,
    wa-qila lahu ru'ya" -> 2); a denied companionship ("wahima man dhakarahu
    fi al-sahaba") is not generation 1."""
    if not raw or raw.strip() in ("", "-"):
        return None
    n = _norm(raw)
    for word, value in _ORDINALS:
        if word in n:
            return value
    status = companion_status(raw)
    if status in ("affirmed", "disputed"):
        return 1
    if re.search(r"\bمخضرم\b|كبار التابعين", n):
        return 2  # Ibn Hajar puts the mukhadramun and the senior Tabi'un in his second generation
    return None
