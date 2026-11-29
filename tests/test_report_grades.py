"""A named scholar's grade per report (the four Sunan, as sunnah.com prints
it), the compiler's own note, and Ibn Hajar's generation numbers.

ISNAD grades nothing itself: every grade carries the scholar's name, and the
words are kept as printed. Spot values were read on the cached sunnah.com
pages and the source texts."""

from pathlib import Path

import pytest

from isnad import analysis as A

ROOT = Path(__file__).resolve().parents[1]
GRADES = ROOT / "data" / "references" / "sunnah_grades.tsv"
CITES = ROOT / "data" / "references" / "sunnah_com.tsv"


def _tsv(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    cols = lines[0].split("\t")
    return [dict(zip(cols, l.split("\t"))) for l in lines[1:] if l]


@pytest.fixture(scope="module")
def grades():
    return _tsv(GRADES)


def test_grades_name_their_scholar_and_cover_only_the_four_sunan(grades):
    assert len(grades) > 18000
    assert {g["by"] for g in grades} == {"albani", "darussalam"}
    assert {g["id"][:2] for g in grades} == {"SD", "JT", "SN", "IM"}  # never al-Bukhari or Muslim
    assert all(g["grade"] and g["class"] in {"sahih", "hasan", "daif", "mawdu", "mixed", "other"} for g in grades)
    # al-Albani grades Abu Dawud, Darussalam's edition the other three (one
    # Ibn Majah and one Tirmidhi entry carry al-Albani's grade on sunnah.com)
    assert sum(g["by"] == "albani" and g["id"].startswith("SD") for g in grades) > 4800
    assert sum(g["by"] == "albani" and not g["id"].startswith("SD") for g in grades) <= 2


def test_every_graded_report_has_a_citable_sunnah_com_number(grades):
    cited = {r["id"]: r["cite"] for r in _tsv(CITES)}
    assert all(cited.get(g["id"]) == g["cite"] for g in grades)


@pytest.mark.parametrize("hid,by,grade", [
    ("SD-HD0001", "albani", "Hasan Sahih"),
    ("SD-HD0003", "albani", "Da'if"),
    ("SD-HD4104", "albani", "Sahih"),  # Abu Dawud himself calls its chain mursal: see the compiler's note
    ("JT-HD0001", "darussalam", "Sahih"),
    ("JT-HD0003", "darussalam", "Hasan"),
    ("SN-HD0001", "darussalam", "Sahih"),
    ("IM-HD2217", "darussalam", "Da'if"),
])
def test_spot_grades_as_sunnah_com_prints_them(grades, hid, by, grade):
    assert {(g["by"], g["grade"]) for g in grades if g["id"] == hid} == {(by, grade)}


def test_a_repeated_sunnah_com_number_takes_the_grade_of_the_matched_text(grades):
    # sunnah.com shows two entries numbered 945 in al-Tirmidhi (Sahih, then
    # Da'if); our 946 is the text of its second 946-labelled entry (Da'if) and
    # our 944 has no grade line at all
    got = {g["id"]: g["grade"] for g in grades if g["id"] in ("JT-HD0944", "JT-HD0945", "JT-HD0946")}
    assert got == {"JT-HD0945": "Sahih", "JT-HD0946": "Da'if"}


def test_two_graders_on_one_report_are_both_kept(grades):
    assert {(g["by"], g["grade"]) for g in grades if g["id"] == "JT-HD2376"} == {("albani", "Sahih"), ("darussalam", "Hasan")}


def test_store_links_reports_to_their_grader(store):
    rows = store.run("MATCH (h:Hadith)-[g:GRADED]->(c:Critic) RETURN h.collection AS c, c.id AS by, count(*) AS n")
    by = {(r["c"], r["by"]): r["n"] for r in rows}
    for book in ("SD", "JT", "SN", "IM"):  # al-Albani and Zubair Ali Za'i on all four Sunan
        assert by.get((book, "albani"), 0) > 3000 and by.get((book, "zubair_ali_zai"), 0) > 3000
    assert by.get(("JT", "darussalam"), 0) > 3000 and not any(c in ("SB", "SM") for c, _ in by)
    assert store.one("MATCH (c:Critic) RETURN count(c) AS n")["n"] == 5


URDU = ROOT / "data" / "references" / "urdubooks_grades.tsv"


@pytest.mark.parametrize("hid,by,grade", [
    ("SD-HD4104", "zubair_ali_zai", "ضعيف"),  # al-Albani: Sahih; Abu Dawud: mursal
    ("JT-HD0014", "albani", "صحيح"),
    ("JT-HD0014", "zubair_ali_zai", "إسناده ضعيف"),
    ("SN-HD0001", "albani", "صحيح ق وليس عند خ العدد"),
    ("SN-HD2205", "zubair_ali_zai", "حسن"),
    ("IM-HD2217", "zubair_ali_zai", "صحيح"),  # Darussalam on sunnah.com: Da'if; never merged
])
def test_spot_grades_as_islamicurdubooks_prints_them(hid, by, grade):
    got = {(g["by"], g["grade"]) for g in _tsv(URDU) if g["id"] == hid}
    assert (by, grade) in got


def test_zai_keeps_his_reasons_and_al_albanis_two_sources_agree():
    urdu = _tsv(URDU)
    reasons = {g["id"]: g["detail"] for g in urdu if g["by"] == "zubair_ali_zai"}
    assert "إسناده ضعيف" in reasons["SD-HD4104"] and "عائشة" in reasons["SD-HD4104"]
    # al-Albani on Abu Dawud, read twice: sunnah.com (English) and
    # islamicurdubooks.com (Arabic) give the same verdict class
    en = {g["id"]: g["class"] for g in _tsv(GRADES) if g["by"] == "albani" and g["id"].startswith("SD")}
    ar = {g["id"]: g["class"] for g in urdu if g["by"] == "albani" and g["id"].startswith("SD")}
    both = [i for i in en if i in ar and "other" not in (en[i], ar[i]) and "mixed" not in (en[i], ar[i])]
    assert len(both) > 4000
    assert sum(en[i] == ar[i] for i in both) / len(both) > 0.97


def test_report_card_and_gate_carry_the_named_grade(store):
    card = A.trace("abudawud 3", store)["report"]
    # al-Albani as sunnah.com prints him, Zubair Ali Za'i from the page the report comes from
    assert [(g["scholar"], g["grade"]) for g in card["grades"]] == [("al-Albani", "Da'if"), ("Zubair Ali Za'i", "ضعيف")]
    assert "al-Albani: Da'if" in card["grading"] and "Za'i" in card["grading"] and "not ISNAD's" in card["grading"]
    bukhari = A.trace("bukhari 1", store)["report"]
    # no grade per report in the two Sahihs: the site's ruling for the whole book, verbatim
    assert bukhari["grades"] == [] and bukhari["grading"].startswith("Sahih, as a report of Sahih al-Bukhari")
    assert "أحاديث صحيح البخاريّ كلّها صحيحة" in bukhari["grading"] and "mu'allaq" in bukhari["grading"]
    muslim = A.trace("muslim 1907a", store)["report"]
    assert "أحاديث صحيح مسلم كلها صحيحة" in muslim["grading"]


def test_the_compilers_own_note_is_kept_verbatim(store):
    note = store.one("MATCH (h:Hadith {id: 'SD-HD4104'}) RETURN h.compiler_note AS n")["n"]
    assert note.startswith("قَالَ أَبُو دَاوُد") and "مُرْسَلٌ" in note and "خَالِدُ بْنُ دُرَيْكٍ" in note
    counts = {r["c"]: r["n"] for r in store.run(
        "MATCH (h:Hadith) WHERE h.compiler_note IS NOT NULL RETURN h.collection AS c, count(*) AS n")}
    assert counts.get("JT", 0) > 3000  # al-Tirmidhi's own verdicts ("hadha hadith hasan sahih")
    assert "SM" not in counts and "IM" not in counts  # there the formula names a later transmitter


def test_generations_are_ibn_hajars_where_he_gives_one(store):
    yahya = store.one("MATCH (n:Narrator) WHERE n.name_en = \"Yahya ibn Sa'id al-Ansari\" "
                      "RETURN n.generation AS g, n.generation_sh AS sh, n.generation_source AS src")
    assert (yahya["g"], yahya["sh"], yahya["src"]) == (5, 6, "Ibn Hajar")  # "min al-khamisa"
    b = A.breadth("bukhari 1", store)
    single = [l["generation"] for l in b["layers"] if l["covers_all"] and l["breadth"] == 1]
    assert single == [1, 2, 4, 5]  # Umar, Alqama, Muhammad al-Taymi, Yahya


@pytest.mark.parametrize("hid,cite,url", [
    # a short "nahwahu" record matched a different hadith of the same words
    ("JT-HD0226", "226", "https://sunnah.com/tirmidhi:226"),
    # sunnah.com prints a mistyped number on the entry ("1955" for 1965): our
    # standard number is cited, with the chapter page that holds the text
    ("IM-HD1965", "1965", "https://sunnah.com/ibnmajah/9"),
    # Muslim's two-letter sub-numbers link to their own entry
    ("SM-HD4968", "715aa", "https://sunnah.com/muslim:715aa"),
    # a chain the book gives twice a few entries apart takes the one in order
    ("SN-HD2205", "2203", "https://sunnah.com/nasai:2203"),
])
def test_citation_corrections(hid, cite, url):
    row = {r["id"]: r for r in _tsv(CITES)}[hid]
    assert (row["cite"], row["url"]) == (cite, url)
