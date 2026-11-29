"""Gazetteer lookups and English transliteration of narrator names."""

from gazetteer import lookup, split_places
from translit import transliterate


def test_city_lookup_handles_prefixes_and_spelling():
    assert lookup("المدينة")[1] == "Medina"
    assert lookup("نزيل بغداد")[1] == "Baghdad"
    assert lookup("وبغداد")[1] == "Baghdad"
    assert lookup("سر من رأى")[1] == "Samarra"
    assert lookup("مكان غير معروف") is None


def test_split_places():
    assert split_places("المدينة, الأنبار، بغداد") == ["المدينة", "الأنبار", "بغداد"]
    assert split_places(None) == []


def test_transliterate_common_names():
    assert transliterate("عمر بن الخطاب العدوي") == ("Umar ibn al-Khattab al-Adawi", True)
    assert transliterate("أبو هريرة الدوسي")[0] == "Abu Hurayra al-Dawsi"
    assert transliterate("عبد الله بن عمر")[0] == "Abdullah ibn Umar"
    assert transliterate("عبد الرحمن بن عوف")[0].startswith("Abd al-Rahman ibn")


def test_unknown_token_falls_back_and_is_flagged():
    name, exact = transliterate("زيد بن قرطوسي")
    assert name.startswith("Zayd ibn") and exact is False


def test_ubayy_is_not_abi():
    assert transliterate("أبي بن كعب الأنصاري")[0] == "Ubayy ibn Ka'b al-Ansari"
    assert transliterate("الحكم بن أبي العاص")[0] == "Al-Hakam ibn Abi al-As"
