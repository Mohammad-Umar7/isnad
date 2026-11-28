"""Arabic folding, name tokens and matn extraction."""

from isnad.arabic import content_tokens, fold, name_tokens
from isnad.matn import containment, extract_matn, shingles


def test_fold_removes_tashkil_and_unifies_letters():
    assert fold("إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ") == "انما الاعمال بالنيات"
    assert fold("مُوسَى") == "موسي"
    assert fold("هُرَيْرَةَ") == "هريره"


def test_name_tokens_keep_compound_names_whole():
    assert name_tokens("عبد الله بن الزبير") == ["عبد_الله", "بن", "الزبير"]
    assert name_tokens("أبو بكر ابن أبي شيبة") == ["ابو_بكر", "بن", "ابو_شيبه"]
    assert "بن" not in content_tokens("يحيى بن سعيد")


def test_extract_matn_prefers_quoted_span():
    text = 'حَدَّثَنَا فُلَانٌ ، قَالَ رَسُولُ اللَّهِ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ : " إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ وَإِنَّمَا لِكُلِّ امْرِئٍ مَا نَوَى " .'
    assert fold(extract_matn(text)).startswith("انما الاعمال بالنيات")


def test_shingle_containment():
    a = shingles("انما الاعمال بالنيات وانما لكل امري ما نوي")
    b = shingles("الاعمال بالنيات وانما لكل امري ما نوي فمن كانت هجرته")
    assert containment(a, b) > 0.7
    assert containment(a, shingles("كلام مختلف تماما عن هذا النص")) == 0
