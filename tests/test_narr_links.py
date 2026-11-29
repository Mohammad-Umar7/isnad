"""Linking vetoes and display names (2026-11 narrator audit)."""

from resolve_narrators import MANUAL_VETO, death_gap, veto
from translit import disambiguators, transliterate


def ar(ar_id=1, year=None, lo=None, hi=None):
    return {"ar_id": ar_id, "death_year": year, "death_min": lo, "death_max": hi}


def test_death_gap_uses_the_dictionarys_interval():
    assert death_gap(161, ar(year=159, lo=159, hi=162)) == 0
    assert death_gap(170, ar(year=159, lo=159, hi=162)) == 8
    assert death_gap(None, ar(year=159, lo=159, hi=162)) is None


def test_a_death_gap_over_15_years_vetoes_the_candidate():
    sh = {"id": "HNX", "death_year": 120, "generation": 2}
    assert veto(sh, ar(year=81, lo=81, hi=100)) == "death years 20 years apart"
    assert veto(sh, ar(year=110, lo=105, hi=110)) is None


def test_a_death_impossible_for_the_generation_vetoes_weak_name_matches():
    tabii = {"id": "HNX", "death_year": None, "generation": 3}
    assert "impossible for generation 3" in veto(tabii, ar(year=8, lo=8, hi=8))  # Ayman: Companion killed at Hunayn
    companion = {"id": "HNY", "death_year": None, "generation": 1}
    # Mu'awiya ibn Hayda: the dictionary's "161-170" is its own error; a long shared lineage keeps the link
    assert veto(companion, ar(lo=161, hi=170), lineage=6) is None
    assert veto(companion, ar(lo=161, hi=170), lineage=3) is not None


def test_manual_vetoes_from_the_audit():
    assert ("HN00739", 11919) in MANUAL_VETO  # Ayman
    assert ("HN06273", 2334) in MANUAL_VETO  # Ayyash ibn al-Azraq vs al-Raqqam
    assert veto({"id": "HN00739", "generation": 3}, ar(ar_id=11919, year=8, lo=8, hi=8)).startswith("manual")


def test_transliteration_of_companions():
    assert transliterate("أبي بن كعب الأنصاري") == ("Ubayy ibn Ka'b al-Ansari", True)
    assert transliterate("عبد الله بن أبي")[0] == "Abdullah ibn Ubayy"
    assert transliterate("ابن أبي شيبة العبسي")[0] == "Ibn Abi Shayba al-Absi"
    assert transliterate("معاذ بن جبل الأنصاري") == ("Mu'adh ibn Jabal al-Ansari", True)
    assert transliterate("فاطمة بنت رسول الله") == ("Fatima bint Rasul Allah", True)
    assert transliterate("سودة بنت زمعة القرشية") == ("Sawda bint Zam'a al-Qurashiyya", True)
    assert transliterate("محمد بن إدريس الشافعي") == ("Muhammad ibn Idris al-Shafi'i", True)


def test_shared_names_get_a_qualifier_only_when_shared():
    people = [
        {"id": "A", "name_en": "Abdullah ibn Umar al-Adawi", "generation": 1, "death_year": 73,
         "teknonym": "أبو عبد الرحمن", "lineage": "المكي, المدني, القرشي, العدوي"},
        {"id": "B", "name_en": "Abdullah ibn Umar al-Adawi", "generation": 7, "death_year": 171,
         "teknonym": "أبو عبد الرحمن", "lineage": "العمري, المدني, القرشي, العدوي"},
        {"id": "C", "name_en": "Shu'ba ibn al-Hajjaj al-Ataki", "generation": 7, "death_year": 160,
         "teknonym": None, "lineage": None},
    ]
    names = disambiguators(people)
    assert names["A"] == "Abdullah ibn Umar al-Adawi (Companion, d. 73)"
    assert names["B"] == "Abdullah ibn Umar al-Adawi (al-Umari, d. 171)"
    assert "C" not in names
