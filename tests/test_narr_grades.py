"""Grade texts that the first mapper mislabelled (2026-11 narrator audit).

Each case is real AR-Sanad wording; the expected value is what the Arabic says.
"1d" = Companion (disputed), "mixed" = critics disagree (no single rank)."""

import pytest

from grades import DISPUTED_COMPANION_LABEL, MIXED_LABEL, map_grade, parse_tabaqa


def got(raw, context=(), tabaqa=None, override=False):
    g = map_grade(raw, context, tabaqa, context_overrides=override)
    if g.mixed:
        return "mixed"
    if g.rank == 1 and g.disputed_companion:
        return "1d"
    return g.rank


SADUQ_WITH_WEAKNESS = [
    "صدوق ، له أوهام", "صدوق ، يهم", "صدوق ، سيء الحفظ", "صدوق يغلط", "صدوق، ضعيف الحفظ", "صدوق ، اختلط بآخره",
    "صدوق ، تغير حفظه بآخره", "صدوق ، رمي بالقدر", "صدوق قد يخطئ", "صدوق ، فيه لين", "صدوق تكلم فيه للتشيع",
]


@pytest.mark.parametrize("raw", SADUQ_WITH_WEAKNESS)
def test_saduq_with_a_weakness_is_rank_5_whatever_the_punctuation(raw):
    assert got(raw) == 5


@pytest.mark.parametrize("raw", ["صدوق", "صدوق عابد", "صدوق فقيه إمام", "صدوق ، إمام", "صدوق ، ضعفه الأزدي بلا حجة",
                                 "صدوق ، تكلم فيه بلا حجة", "صدوق ، ووهم من ذكره في الصحابة"])
def test_plain_saduq_is_rank_4(raw):
    assert got(raw) == 4


@pytest.mark.parametrize("raw,rank", [
    ("غير ثقة", 10), ("ليس بثقة", 10), ("قال النسائي : ليس ثقة", 10), ("غير حجة", 8), ("ليس بحجة", 8),
    ("قال البخاري : لا يكتب حديثه", 10), ("قال أبو حاتم : لا يحتج به", 8),
])
def test_negations_are_never_praise(raw, rank):
    assert got(raw) == rank


@pytest.mark.parametrize("raw,rank", [
    ("ثقة ، لم يصب من ضعفه", 3), ("ثقة ، تكلم فيه بلا حجة", 3), ("ثقة ، لم يثبت أن النسائي ضعفه", 3),
    ("وثقه ابن معين والنسائي ، وأغرب ابن عبد البر فقال : لا يحتج به", 4),
    ("ضعفوه ، فلا عبرة بذكر ابن حبان له في  الثقات", 8),
    ("ثقة ثبت عالم بالتفسير ، لم يثبت تكذيبه عن ابن عمر ، ولا تثبت عنه بدعة", 2),  # Ikrima
    ("متروك ، وأفحش الحاكم فرماه بالوضع", 10),
    ("كذبه الشعبي في رأيه ورمي بالرفض ، وفي حديثه ضعف", 8),  # al-Harith al-A'war: "lying" about his opinions
    ("من ثقات الأمراء ، وكان عارفا بالحرب ، فكان أعداؤه يرمونه بالكذب ، من الثانية", 3),  # al-Muhallab
])
def test_refuted_statements_are_masked(raw, rank):
    assert got(raw) == rank


@pytest.mark.parametrize("raw,rank", [
    ("رماه ابن معين بالكذب ، ونسبه صالح جزرة وغيره إلى الوضع.", 11),  # was "Truthful"
    ("كذبه أحمد وغيره", 11), ("رموه بالوضع", 12), ("اتفق النقاد على تكذيبه", 12), ("كذاب", 12),
    ("متروك ، اتهمه بالكذب أبو داود وغيره", 11), ("قال أحمد : كذاب خبيث", 12),
])
def test_lying_and_forgery_win(raw, rank):
    assert got(raw) == rank


@pytest.mark.parametrize("raw,rank", [
    ("قال الفلاس : ما رأيت أحفظ منه . وقال صالح جزرة : هو أحفظ من أدركنا عند المذاكرة", 2),  # Ibn Abi Shayba
    ("شيخ خرسان", None),  # Ibn al-Mubarak: a title of place, no grade
    ("شيخ الإسلام ، الحافظ الفقيه الزاهد ،  وكان رأسا في العلم والعبادة", 2),  # al-Awza'i
    ("من الأئمة الثقات عند الأعمش عنه ألف حديث", 3),  # Abu Salih al-Samman
    ("من ثقات العلماء", 3), ("ذكره ابن حبان في الثقات", 6), ("وثقه ابن حبان", 6),
    ("قال أبو حاتم : شيخ", 6), ("شيخ مستور", 7), ("شيخ مقبول", 6),
    ("الفقيه الحافظ ، متفق على جلالته وإتقانه وثبته", 2),  # al-Zuhri, unranked before
    ("صالح", 4), ("قال النسائي : صالح", 4), ("صالح خير ، ضعفوه", 8),
    ("ثبت في القراءة ، واهي الحديث ، قال البخاري : تركوه", 10), ("حافظ له أوهام", 5),
    ("الحافظ ، وثقه جماعة والأولى تركه ،  قال يعقوب بن شيبة : كثير المناكير", 10),
    ("أحد الحفاظ ، وليس بالثبت ، قال الدارقطني : لا يزال عندي فيه لين", 6),
    ("قال أبو داود : كتبت عنه خمسين ألف حديث ، ولولا سلامة فيه ترك حديثه ، قلت : وثقه غير واحد", 3),
    ("يقال : هو حميد الطويل ، وإلا فمجهول", 9),
])
def test_words_that_are_not_grades(raw, rank):
    assert got(raw) == rank


@pytest.mark.parametrize("raw", [
    "وثقه أحمد ، وضعفه يحيى", "ضعفه أحمد ، وقال ابن معين : لا بأس به", "ضعفه النسائي ، ووثقه غيره",
    "قال أحمد : ثقة ، لم يكن يكذب . وقال ابن معين : كذاب ، قيل له : فأحمد يحدث عنه ؟",
    "وثق ، وقال أبو داود : كذاب",
    "تابعي كبير ، فاتته الصحبة بليال ،  وثقوه . وقال ابن المديني عن يحيى بن سعيد : منكر الحديث",
])
def test_mixed_verdicts(raw):
    g = map_grade(raw)
    assert g.mixed and g.rank is None and g.label == MIXED_LABEL
    assert g.rank_min is not None and g.rank_max is not None and g.rank_min < g.rank_max


def test_one_critic_is_not_mixed():
    # Abu Hatim's own "mahalluhu al-sidq, la yuhtajju bihi" is one verdict
    assert got("قال أبو حاتم : محله الصدق ، ولا يحتج به") == 5


def test_quoted_critic_is_attributed():
    g = map_grade("قال أبو حاتم : ثقة مأمون متعبد")
    assert g.rank == 3 and g.verdict == "quoted" and g.quoted == ("ابو حاتم",)
    assert map_grade("ثقة").verdict == "own" and map_grade("ثقة").quoted == ()


@pytest.mark.parametrize("raw,want", [
    ("لا تثبت له صحبة قال عروة بن الزبير : مروان لا يتهم في الحديث", None),  # Marwan ibn al-Hakam
    ("صدوق ، ووهم من ذكره في الصحابة", 4), ("ثقة ، ووهم من عده في الصحابة", 3),
    ("وكان مع سليمان كالوزير وولي الخلافة بعده فعد مع الخلفاء الراشدين", None),  # Umar ibn Abd al-Aziz
    ("يقال : له رؤية ولا تثبت ، وهو ثقة", 3), ("ثقة من كبار التابعين ويقال : له رؤية", 3),
    ("مختلف في صحبته ، والصواب أن الصحبة لأبيه", None), ("مختلف في صحبته ، والصحيح أنه مخضرم ثقة", 3),
    ("مقبول ، من الثانية ، وقيل : له رؤية", 6), ("ثقة ، وقيل : له صحبة", 3),
    ("قال يحيى الذماري عنه : لقيت مائة صحابي ، صدوق", 4), ("ثقة ، من أبناء كبار الصحابة", 3),
    ("قال البخاري : له صحبة ، فوهم", None), ("ثقة ، يرسل عن الصحابة", 3),
])
def test_non_companions_are_not_rank_1(raw, want):
    assert got(raw) == want


@pytest.mark.parametrize("raw", ["صحابي", "له صحبة", "له رؤية", "له ولأبيه صحبة", "أم المؤمنين", "أحد العشرة",
                                 "الصحابي الجليل ، حافظ الصحابة", "من قدماء الصحابة", "شهد بيعة الرضوان",
                                 "أسلم عام خيبر وصحب وكان فاضلا",  # Imran ibn Husayn
                                 "كان أول مولود في الإسلام بالمدينة من المهاجرين",  # Ibn al-Zubayr
                                 "خليفة رسول الله صلى الله عليه وسلم"])  # Abu Bakr
def test_companions(raw):
    assert got(raw) == 1


def test_caliph_title_needs_a_companion_context():
    umar = "أمير المؤمنين مشهور جم المناقب"
    assert got(umar, context=["صحابي"]) == 1  # Umar ibn al-Khattab, tabaqa "sahabi"
    assert got(umar) is None  # the title alone proves nothing
    assert got("أمير المؤمنين في الحديث") == 2  # Shu'ba


def test_praise_in_a_companions_entry_is_not_a_grade():
    # al-Dhahabi on Abu Hurayra; Ibn Hajar calls him "al-sahabi al-jalil"
    raw = "كان حافظا متثبتا ذكيا مفتيا ، صاحب صيام وقيام"
    assert got(raw, context=["الصحابي الجليل ، حافظ الصحابة"], override=True) == 1
    assert got("ثقة", context=["صحابي"]) == 3  # a critic's own grade is not overridden without the flag


@pytest.mark.parametrize("raw", ["مختلف في صحبته", "يقال : له صحبة", "صحابي ، وقيل : لا صحبة له",
                                 "له صحبة ، إلا أن الإسناد إليه بذلك واه", "له صحبة ، وقيل : إنه مخضرم . ثقة"])
def test_disputed_companions(raw):
    g = map_grade(raw)
    assert g.rank == 1 and g.disputed_companion and g.label == DISPUTED_COMPANION_LABEL


def test_tabaqa_respects_denials_and_mukhadram():
    assert parse_tabaqa("من الثانية ، ووهم من ذكره في الصحابة") == 2
    assert parse_tabaqa("من صغار الصحابة") == 1
    assert parse_tabaqa("مخضرم ، وقيل : له صحبة") == 2
    assert parse_tabaqa("ووهم من زعم أن له صحبة") is None
