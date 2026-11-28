"""Critics' verbal grades map onto Ibn Hajar's twelve ranks."""

from grades import map_grade, parse_tabaqa


def test_core_ranks():
    cases = {
        "صحابي": 1, "ثقة ثبت": 2, "ثقة حافظ": 2, "ثقة": 3, "صدوق": 4, "صدوق يهم": 5,
        "مقبول": 6, "مستور": 7, "ضعيف": 8, "مجهول": 9, "متروك": 10, "متهم بالكذب": 11, "كذاب": 12,
    }
    for raw, rank in cases.items():
        assert map_grade(raw).rank == rank, raw


def test_unknown_phrase_keeps_raw_and_no_rank():
    g = map_grade("كلام لا يدل على مرتبة")
    assert g.rank is None and g.raw


def test_disputed_companion_flag():
    g = map_grade("مختلف في صحبته")
    assert g.rank == 1 and g.disputed_companion


def test_empty_cells():
    assert map_grade("-") is None and map_grade(None) is None


def test_tabaqa():
    assert parse_tabaqa("من السادسة") == 6
    assert parse_tabaqa("الحادية عشرة") == 11
    assert parse_tabaqa("صحابي") == 1
    assert parse_tabaqa("-") is None
