"""The verification gate's three verdicts.

The fabricated case is a deliberately synthetic, chain-letter style sentence
written for this test. It is not, and does not imitate, any religious text."""

from isnad.verify import ALTERED, NOT_FOUND, VERIFIED, verify

BUKHARI_1_EN = ("The reward of deeds depends upon the intentions and every person will get the reward "
                "according to what he has intended.")
BUKHARI_1_AR = "إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ ، وَإِنَّمَا لِكُلِّ امْرِئٍ مَا نَوَى"


def test_exact_english_is_verified(store):
    r = verify(BUKHARI_1_EN, store)
    assert r["verdict"] == VERIFIED
    assert r["match"]["label"] == "Sahih al-Bukhari 1"
    assert "intentions" in r["match"]["stored_text"]
    assert r["match"]["versions"] == 15


def test_exact_arabic_is_verified(store):
    r = verify(BUKHARI_1_AR, store)
    assert r["verdict"] == VERIFIED and r["language"] == "ar"


def test_inserted_clause_is_altered_and_shown(store):
    r = verify(BUKHARI_1_EN.replace("every person", "every person who fasts on Monday"), store)
    assert r["verdict"] == ALTERED
    added = " ".join(d["quote"] for d in r["diff"] if d["op"] == "added")
    assert "fasts on Monday" in added


def test_arabic_insertion_is_altered(store):
    r = verify("إنما الأعمال بالنيات وإنما لكل امرئ ما نوى وأحب الأعمال إلى الله الصيام", store)
    assert r["verdict"] == ALTERED
    assert any("الصيام" in d["quote"] for d in r["diff"] if d["op"] == "added")


def test_synthetic_text_is_not_found_and_not_called_fabricated(store):
    r = verify("Whoever shares this message with ten people will receive good news before the week is over.", store)
    assert r["verdict"] == NOT_FOUND
    assert "does not show that the text is fabricated" in r["reason"]


def test_paraphrase_is_not_diffed(store):
    r = verify("Actions are judged by intentions, and each person gets what they intended.", store)
    assert r["verdict"] == NOT_FOUND
    assert "diff" not in r
    assert r["closest"]["versions"] == 15


def test_too_short(store):
    assert verify("deeds intentions", store)["verdict"] == NOT_FOUND
