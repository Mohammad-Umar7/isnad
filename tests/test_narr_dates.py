"""AR-Sanad date cells become intervals (2026-11 narrator audit)."""

import pytest

from parse_ar_sanad import TAQRIB_DEATH, parse_date


@pytest.mark.parametrize("raw,year,lo,hi", [
    # several opinions: the range of all of them; display year = the first, flagged as such
    ("159 هـ أو 160 هـ  أو  161 هـ أو   162 هـ", 159, 159, 162),
    # a decade (al-Dhahabi files deaths by decade) is a range, never an exact year
    ("121 هـ : 130 هـ", None, 121, 130),
    ("بين 121 هـ و130 هـ", None, 121, 130),
    # bounds and approximations
    ("بعد 120 هـ", None, 121, 130),
    ("قبل سنة 100 هـ", None, 90, 99),
    ("120 هـ ، أو بعدها", 120, 120, 125),
    ("100 هـ تقريبا", 100, 95, 105),
    ("في حدود 170 هـ", 170, 165, 175),
    ("نيف و 310 هـ", None, 311, 319),
    ("160 هـ وبضع", None, 163, 169),
    ("بعد التسعين", None, 91, 99),
    ("سنة بضع وعشرين ومائة", None, 123, 129),
    ("قبل 60 هـ بيسير", None, 57, 59),
    # eras and events
    ("في خلافة عثمان", None, 23, 35),
    ("في ولاية خالد بن عبد الله على العراق", None, 105, 120),  # "ala al-Iraq" is not Ali's caliphate
    ("أيام الوليد بن يزيد", None, 125, 126),
    ("استشهد بأحد", 3, 3, 3),
    ("قتل يوم الحرة", 63, 63, 63),
])
def test_deaths(raw, year, lo, hi):
    d = parse_date(raw)
    assert (d["year"], d["min"], d["max"]) == (year, lo, hi)
    assert d["text"] == raw.strip().strip(".").strip()


@pytest.mark.parametrize("raw,year", [
    ("قال ابن سعد : 152 هـ ، البخاري وغيره : 159 هـ (وهو الصحيح) ، وقال محمد بن عزيز : 160 هـ", 159),
    ("68 هـ ، وقيل : 58 هـ ، والأول أصح", 68),
    ("قال أبو عوانة ، وعبد الله بن داود : 147 هـ . وقال وكيع ، وغير واحد : 148 هـ . وصححه الخطيب . وقيل : 145 هـ",
     148),
    ("قال الواقدي : مات سنة 117 هـ ، وهو وهل ، وقال الذهلي : مات قبل الحسن أظن سنة 107 هـ", 107),
])
def test_the_dictionarys_preference_wins_over_order(raw, year):
    assert parse_date(raw)["year"] == year


@pytest.mark.parametrize("raw,year,lo,hi", [
    ("بعد البعثة بـ 4 ، أو 5 سنين", -9, -10, -7),  # Aisha: about 9 years before the Hijra, not "4 AH"
    ("قبل الهجرة بـ 27 سنة", -27, -27, -27),  # Asma' bint Abi Bakr
    ("قبل الهجرة بثلاث سنين  ، أو أربع ، وقيل : بخمس ، والأول أثبت", -3, -5, -3),  # Ibn Abbas
    ("قبل البعثة بـ 22 سنة", -35, -36, -34),  # Muhammad ibn Maslama
    ("قبل الفيل بـ 12سنة ،أو : بـ 13 سنة", -65, -68, -63),  # Hakim ibn Hizam
    ("في السنة الرابعة من نبوة النبي -صلى الله عليه وسلم-", -9, -10, -8),
])
def test_births_counted_from_another_era(raw, year, lo, hi):
    d = parse_date(raw)
    assert (d["year"], d["min"], d["max"]) == (year, lo, hi)


def test_ages_and_people_are_not_years():
    d = parse_date("شهد بدرا ، وهو ابن 20  سنة")  # Mu'adh ibn Jabal: an age at Badr (2 AH)
    assert d["year"] is None and (d["min"], d["max"]) == (-19, -18)
    d = parse_date("قبل ابن المقرئ بــ 12سنه")  # relative to a person: no year at all
    assert d["year"] is None and d["min"] is None and d["text"]
    assert parse_date("مات وله 77 سنة سنة 150 هـ")["year"] == 150


def test_taqrib_preferences_cover_the_famous_minority_first_cells():
    assert TAQRIB_DEATH[434][0] == 161  # al-Thawri, AR cell starts "159"
    assert TAQRIB_DEATH[192][0] == 198  # Ibn Uyayna, AR cell starts "197"
    assert TAQRIB_DEATH[663][0] == 179  # Hammad ibn Zayd, AR cell starts "177"
    assert TAQRIB_DEATH[42][0] == 94  # Sa'id ibn al-Musayyib, AR cell starts "87"


def test_empty_cells():
    assert parse_date("-") == {"year": None, "min": None, "max": None, "text": None, "basis": None}
    assert parse_date(None)["text"] is None
