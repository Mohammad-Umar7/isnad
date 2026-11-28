"""Map a critic's verbal judgement onto Ibn Hajar's twelve ranks.

Ibn Hajar al-Asqalani (d. 852 AH) opens his *Taqrib al-Tahdhib* by defining
twelve ranks (maratib) for the narrators he describes. We use his scale as the
common ordinal because it is the source of most grades in AR-Sanad and because
it is published, not invented here:

  1  Companions                          sahabi
  2  emphasised praise                   thiqa thiqa, thiqa hafiz, thiqa thabt
  3  reliable                            thiqa, mutqin, thabt, 'adl
  4  truthful, slightly below rank 3     saduq, la ba'sa bihi
  5  truthful with a weakness            saduq yahim, saduq yukhti', lahu awham
  6  acceptable when corroborated        maqbul (else layyin al-hadith)
  7  concealed (more than one narrated from him, not declared reliable)  mastur
  8  weak                                da'if
  9  unknown (only one narrated from him) majhul
  10 abandoned                           matruk, wahi al-hadith, saqit
  11 accused of lying                    muttaham bil-kadhib
  12 liar / forger                       kadhdhab, wadda'

The mapping is deliberately conservative: when a phrase does not clearly
belong to one rank we return ``None`` and keep the original Arabic, which
ISNAD always shows next to any rank. Nothing in ISNAD turns these ranks into
a verdict on a report; see docs/METHODOLOGY.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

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

_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")


def _norm(s: str) -> str:
    s = _DIACRITICS.sub("", s)
    s = re.sub("[إأآا]", "ا", s)
    s = s.replace("ى", "ي").replace("ة", "ه")
    return re.sub(r"[.،,:;()\[\]]+", " ", s).strip()


# Ordered most-specific first. Each entry: (rank, list of patterns on the
# normalised phrase).
_RULES: list[tuple[int, list[str]]] = [
    (12, [r"كذاب", r"كذبوه", r"وضاع", r"يضع الحديث", r"دجال"]),
    (11, [r"متهم", r"اتهم"]),
    (10, [r"متروك", r"تركوه", r"واهي", r"\bواه\b", r"ساقط", r"منكر الحديث", r"هالك"]),
    (1, [r"صحابي", r"صحابيه", r"صحبه", r"رؤيه", r"بدري", r"الصحابه", r"ام المؤمنين", r"شهد بدرا", r"شهد احدا",
         r"\bاحدي\b", r"حديبي", r"مسلمه الفتح", r"الطلقاء", r"المهاجرات", r"السابقين", r"احد العشره",
         r"سبط رسول الله", r"بنت رسول الله", r"الخلفاء الراشدين"]),
    (2, [r"ثقه ثقه", r"ثقه ثبت", r"ثقه حافظ", r"ثقه حجه", r"ثقه متقن", r"حافظ حجه", r"امام", r"احد الاعلام",
         r"امير المؤمنين", r"^الحافظ$", r"احد الحفاظ", r"الاثبات"]),
    (5, [r"صدوق (يهم|يخطئ|له اوهام|ربما|يغرب|سيء|تغير|اختلط|كثير الخطا|يدلس|فيه|رمي|يتشيع|يرسل)", r"صويلح"]),
    (3, [r"^ثقه", r"\bثقه\b", r"\bثبت\b", r"ثبتا", r"متقن", r"\bحجه\b", r"^عدل", r"وثقوه"]),
    (4, [r"^صدوق", r"\bصدوق\b", r"لا باس به", r"ليس به باس", r"وثقه\s+\S+", r"صالح الحديث", r"\bصالح\b",
         r"\bشيخ\b", r"محله الصدق", r"صدقه"]),
    (6, [r"مقبول", r"لين الحديث", r"فيه لين", r"\bلين\b", r"\bوثق\b", r"\bوثقت\b", r"ليس بالقوي", r"ثقات",
         r"يكتب حديثه"]),
    (7, [r"مستور", r"مجهول الحال", r"لا يعرف حاله", r"لا يعرف حالها"]),
    (8, [r"ضعيف", r"ضعفوه", r"\bضعف\b", r"ضعفه", r"ليس بحجه", r"ليس بقوي", r"فيه نظر", r"لم يصح حديثه"]),
    (9, [r"مجهول", r"لا يعرف", r"لا تعرف", r"لا اعرفه", r"يجهل", r"نكره", r"جهاله"]),
]


@dataclass(frozen=True)
class Grade:
    raw: str
    rank: int | None
    disputed_companion: bool = False

    @property
    def label(self) -> str | None:
        return RANK_LABELS[self.rank][0] if self.rank else None


def map_grade(raw: str | None) -> Grade | None:
    """'صدوق يهم' -> Grade(rank=5). Returns None for an empty/'-' cell."""
    if raw is None:
        return None
    raw = raw.strip()
    if raw in ("", "-"):
        return None
    n = _norm(raw)
    disputed = "مختلف في صحبته" in n or "قيل له صحبه" in n
    if disputed:
        return Grade(raw, 1, disputed_companion=True)
    for rank, patterns in _RULES:
        if any(re.search(p, n) for p in patterns):
            return Grade(raw, rank)
    return Grade(raw, None)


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
    """Ibn Hajar's generation ('min al-sadisa' -> 6; any Companion -> 1)."""
    if not raw or raw.strip() in ("", "-"):
        return None
    n = _norm(raw)
    if "صحاب" in n or "صحبه" in n or "رؤيه" in n:
        return 1
    for word, value in _ORDINALS:
        if word in n:
            return value
    return None
