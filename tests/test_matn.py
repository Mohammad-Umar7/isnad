"""Matn extraction: isnad text is never returned as matn, cross-references
have no matn of their own, and editorial additions stay out of matching."""

import json
from pathlib import Path

import pytest

from isnad.arabic import fold
from isnad.matn import (clean, collapse_doubled_verbs, extract_matn, fold_matn, normalise_text, shingles,
                        split_matn, starts_with_isnad, strip_markup)

DERIVED = Path(__file__).resolve().parents[1] / "data" / "derived"

# the source marks linked narrator names with two spaces on each side
ISNAD = "حَدَّثَنَا  قُتَيْبَةُ بْنُ سَعِيدٍ  ، حَدَّثَنَا  اللَّيْثُ  ، عَنْ  نَافِعٍ  ، عَنْ  ابْنِ عُمَرَ  ، "


def test_quoted_matn_after_the_chain():
    m = split_matn(ISNAD + 'قَالَ : قَالَ رَسُولُ اللَّهِ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ : " لَا يَبِعْ بَعْضُكُمْ عَلَى بَيْعِ بَعْضٍ " .')
    assert m.reason is None
    assert fold(m.matn) == "لا يبع بعضكم علي بيع بعض"


def test_unquoted_matn_after_the_chain():
    # no quotation marks and no salawat: the old extractor returned the whole text
    text = ("وحَدَّثَنَا   يَحْيَى بْنُ يَحْيَى  ، أَخْبَرَنَا   هُشَيْمٌ  ، عَنْ   سُلَيْمَانَ التَّيْمِيِّ  ، عَنْ   أَبِي عُثْمَانَ النَّهْدِيِّ  ، "
            "قَال : قَالَ   عُمَرُ بْنُ الْخَطَّابِ  رَضِيَ اللَّهُ عَنْهُ : بِحَسْبِ الْمَرْءِ مِنَ الْكَذِبِ ، أَنْ يُحَدِّثَ بِكُلِّ مَا سَمِعَ .")
    m = split_matn(text)
    assert fold(m.matn).startswith("بحسب المرء من الكذب")
    assert not starts_with_isnad(m.matn)


@pytest.mark.parametrize("tail", [
    "بِهَذَا الإِسْنَادِ مِثْلَهُ .",
    "بِهَذَا الْإِسْنَادِ نَحْوَهُ .",
    "عَنِ النَّبِيِّ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ بِمِثْلِهِ .",
    "بِإِسْنَادِ مَالِكٍ وَمَعْنَى حَدِيثِهِ ، وَفِي حَدِيثِ سُفْيَانَ ، سَمِعْتُ عُمَرَ عَلَى الْمِنْبَرِ .",
    "فَذَكَرَ نَحْوَهُ ، وَزَادَ فِيهِ مُتَخَشِّعًا .",
    "بِذَلِكَ .",
])
def test_cross_references_have_no_matn(tail):
    m = split_matn(ISNAD + tail)
    assert m.matn == "" and m.reason == "cross_reference" and m.start == -1


def test_chain_without_wording_is_isnad_only():
    m = split_matn(ISNAD + "عَنِ النَّبِيِّ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ .")
    assert m.matn == "" and m.reason == "isnad_only"
    assert split_matn("").reason == "empty" and split_matn(" . ").reason == "empty"


def test_tahwil_second_chain_is_not_matn():
    text = ("حَدَّثَنَا  عَبْدُ الْعَزِيزِ  ، عَنْ  حَفْصِ بْنِ عَاصِمٍ  ، قَالَ : مَرَّ النَّبِيُّ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ بِرَجُلٍ ، "
            "قَالَ : ح وحَدَّثَنِي  عَبْدُ الرَّحْمَنِ  ، قَالَ : حَدَّثَنَا  شُعْبَةُ  ، قَالَ : "
            '" رَأَى رَجُلًا وَقَدْ أُقِيمَتِ الصَّلَاةُ يُصَلِّي رَكْعَتَيْنِ " .')
    m = split_matn(text)
    assert fold(m.matn).startswith("راي رجلا وقد اقيمت الصلاه")


def test_offsets_point_into_the_display_text():
    text = ISNAD + 'قَالَ : " الْحَيَاءُ مِنَ الْإِيمَانِ وَالْإِيمَانُ فِي الْجَنَّةِ " .'
    m = split_matn(text)
    assert normalise_text(text)[m.start:m.end] == m.matn


def test_doubled_isnad_verbs_are_collapsed_but_qala_qala_stays():
    assert collapse_doubled_verbs("حَدَّثَنَا حَدَّثَنَا  مُحَمَّدُ") == "حَدَّثَنَا  مُحَمَّدُ"
    assert collapse_doubled_verbs("وحَدَّثَنَا وحَدَّثَنَا   يَحْيَى") == "وحَدَّثَنَا   يَحْيَى"
    assert collapse_doubled_verbs("قَالَ : قَالَ رَسُولُ اللَّهِ") == "قَالَ : قَالَ رَسُولُ اللَّهِ"


def test_leaked_anchor_markup_is_removed():
    raw = 'عَنْ  أَبِي الزِّنَادِ  ، عَنِ a href="RawyDetails.php?RawyID=4506">الْأَعْرَجِ  ، عَنْ  نَافِعٌa> ، عَنْ  الزُّهْرِيِّ/a> .s'
    out = strip_markup(raw)
    assert "RawyDetails" not in out and "a>" not in out and not out.endswith("s")
    assert "الْأَعْرَجِ" in out and "نَافِعٌ" in out


def test_clean_keeps_the_qquot_fix():
    assert clean("وَقَالَ &qquot; إِنَّكُمْ") == 'وَقَالَ " إِنَّكُمْ'
    assert clean("&quot;x&quot;") == '"x"'


def test_editorial_markers_stay_out_of_matching_not_out_of_display():
    text = 'فِي قِرَاءَةِ عَبْدِ اللَّهِ 0 وَنَادَوْا يَا مَالِ 0 عُتُلٍّ بَعْدَ ذَلِكَ زَنِيمٍ سورة القلم آية 13 قَالَ'
    assert fold_matn(text) == "في قراءه عبد الله ونادوا يا مال عتل بعد ذلك زنيم قال"
    assert "سوره القلم" not in " ".join(" ".join(s) for s in shingles(text))
    # "سورة البقرة" without an aya number is part of the wording
    assert "سوره البقره" in fold_matn("هَذَا مَقَامُ الَّذِي أُنْزِلَتْ عَلَيْهِ سُورَةُ الْبَقَرَةِ")


def test_starts_with_isnad():
    assert starts_with_isnad("حدثنا عبد الله بن يوسف أخبرنا مالك")
    assert starts_with_isnad("عَنْ أَبِي هُرَيْرَةَ قَالَ")
    assert starts_with_isnad("ح وحدثنا")
    assert not starts_with_isnad("حَدَّثَنَا رَسُولُ اللَّهِ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ حَدِيثَيْنِ")
    assert not starts_with_isnad("عَنِ النَّبِيِّ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ")
    assert not starts_with_isnad("إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ")


def test_extract_matn_is_the_display_matn():
    text = ISNAD + 'قَالَ : " إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ وَإِنَّمَا لِكُلِّ امْرِئٍ مَا نَوَى " .'
    assert extract_matn(text) == split_matn(text).matn
    assert extract_matn(ISNAD + "بِهَذَا الإِسْنَادِ مِثْلَهُ .") == ""


# --- the real corpus (data/derived/matn.jsonl, written by pipeline/families.py)

@pytest.fixture(scope="module")
def matn_rows():
    path = DERIVED / "matn.jsonl"
    if not path.exists():
        pytest.skip("data/derived/matn.jsonl not built")
    with path.open(encoding="utf-8") as f:
        return {r["id"]: r for r in map(json.loads, f)}


def test_no_stored_matn_starts_with_an_isnad_verb(matn_rows):
    bad = [k for k, r in matn_rows.items() if r["matn_ar"] and starts_with_isnad(r["matn_ar"])]
    assert bad == []


def test_known_records(matn_rows):
    assert matn_rows["SB-HD0001"]["matn_fold"].startswith("انما الاعمال بالنيات")
    assert matn_rows["SM-HD0009"]["matn_fold"].startswith("بحسب المرء من الكذب")
    assert matn_rows["SM-HD0242"]["no_matn"] == "cross_reference"       # بهذا الإسناد مثله
    assert matn_rows["SM-HD4928"]["no_matn"] == "cross_reference"       # بإسناد مالك ومعنى حديثه
    assert matn_rows["SM-HD4928"]["refers_to"] == "SM-HD4927"
    assert matn_rows["SB-HD2731"]["no_matn"] == "empty"
    for hid in ("SB-HD5184", "SB-HD5488", "IM-HD0991", "IM-HD2759"):   # leaked RawyDetails anchors
        assert "rawydetails" not in matn_rows[hid]["matn_fold"] and matn_rows[hid]["matn_ar"]


def test_no_matn_rows_carry_a_reason(matn_rows):
    for r in matn_rows.values():
        assert bool(r["matn_ar"]) == (r["no_matn"] is None)
        assert (r["matn_start"] >= 0) == bool(r["matn_ar"])
