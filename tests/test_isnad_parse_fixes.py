"""Real reports for the parser's rules on notes inside the isnad, parallel
routes after a Companion and narrative isnads (the seed-13 chain audit).

Each test parses the report's Arabic with the source's own tags
(data/derived/hadith.jsonl and chains.jsonl) and checks the routes against
the chain the Arabic states. Routes are written compiler's teacher first, up
to the Companion. The tests need data/derived and are skipped without it.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
HAVE = all((DERIVED / f).exists() for f in ("hadith.jsonl", "chains.jsonl", "narrators_sh.jsonl",
                                             "narrator_links.jsonl", "narrators_ar.jsonl"))
pytestmark = pytest.mark.skipif(not HAVE, reason="needs data/derived")


def _jsonl(name):
    with (DERIVED / name).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


@pytest.fixture(scope="module")
def parse():
    import isnad_parse as P
    import routes as RT

    narrators = {n["id"]: n for n in _jsonl("narrators_sh.jsonl")}
    ctx = RT.build_context(narrators, _jsonl("narrator_links.jsonl"), _jsonl("narrators_ar.jsonl"))
    texts = {h["id"]: h["text_ar"] for h in _jsonl("hadith.jsonl")}
    chains = defaultdict(list)
    for r in _jsonl("chains.jsonl"):
        chains[r["hadith"]].append((r["pos"], r["narrator"]))

    def run(hid):
        res = P.parse_report(hid, texts[hid], [x for _, x in sorted(chains[hid])][::-1], ctx)
        # compiler's teacher first, as the Arabic reads
        return res, sorted(tuple(reversed(r)) for r in P.routes_of(res))

    return run


def via(res, teacher, student):
    import isnad_parse as P
    return res.hops[(teacher, student or P.COMPILER)].via


# ------------------------------------------------------------------ notes inside the isnad

def test_muslims_teacher_naming_his_wording_does_not_end_the_isnad(parse):
    # Sahih Muslim 368a: «جميعا عن أبي معاوية، قال أبو بكر: حدثنا أبو معاوية، عن الأعمش، عن شقيق،
    # قال: كنت جالسا مع عبد الله وأبي موسى»
    res, routes = parse("SM-HD0818")
    upper = ("HN06936", "HN03629", "HN03825")  # Abu Mu'awiya, al-A'mash, Shaqiq
    assert routes == sorted((t,) + upper + (c,) for t in ("HN08350", "HN05049", "HN07136")
                            for c in ("HN05079", "HN05021"))  # Ibn Mas'ud, Abu Musa


def test_two_teachers_naming_their_wording(parse):
    # Sahih Muslim 2007: «قال أبو بكر: أخبرنا، وقال ابن سهل: حدثنا ابن أبي مريم ...»
    _, routes = parse("SM-HD5236")
    upper = ("HN03284", "HN07278", "HN03499", "HN03672")  # Ibn Abi Maryam, Abu Ghassan, Abu Hazim, Sahl
    assert routes == sorted([("HN07011",) + upper, ("HN06807",) + upper])


def test_compilers_gloss_on_a_name_does_not_end_the_isnad(parse):
    # Sunan Ibn Majah 2835: «عن أبي هاشم الرماني، قال أبو عبد الله: هو يحيى بن الأسود، عن أبي مجلز،
    # عن قيس بن عباد، قال: سمعت أبا ذر»
    _, routes = parse("IM-HD2835")
    upper = ("HN03436", "HN08260", "HN06629", "HN06531", "HN02187")
    assert routes == sorted([("HN08251", "HN04493") + upper, ("HN02446", "HN04493") + upper,
                             ("HN06819", "HN08160") + upper])


@pytest.mark.parametrize("hid,expected", [
    # «أخبرني أبو الحسن، قال أبو داود: أبو الحسن هو مهاجر، قال: سمعت زيد بن وهب»
    ("SD-HD0401", [("HN08053", "HN03795", "HN07689", "HN03160", "HN02187")]),
    # «عن أبي عبيد المذحجي، قال مسلم: أبو عبيد مولى سليمان بن عبد الملك، عن عطاء بن يزيد»
    ("SM-HD1352", [("HN04228", "HN02663", "HN03687", "HN02583", "HN05639", "HN04396")]),
])
def test_glosses_restating_the_narrator(parse, hid, expected):
    assert parse(hid)[1] == expected


def test_wording_variant_of_a_higher_name_is_not_a_hop(parse):
    # Sunan Abi Dawud 62: «قالا: حدثنا عبد الرحمن بن زياد - قال أبو داود: وأنا لحديث ابن يحيى أتقن -
    # عن غطيف، وقال محمد: عن أبي غطيف» : Muhammad ibn Yahya gives his wording of Ghutayf's name;
    # he did not hear Ghutayf
    res, routes = parse("SD-HD0062")
    assert ("HN06370", "HN07323") not in res.hops
    assert routes == sorted([("HN07323", "HN05157", "HN04364", "HN06370", "HN04967"),
                             ("HN07426", "HN06343", "HN04364", "HN06370", "HN04967")])


def test_bi_hadha_al_hadith_then_their_shared_teacher(parse):
    # Sunan Abi Dawud 485: «... الدمشقيان، بهذا الحديث وهذا لفظ يحيى بن الفضل، قالوا: حدثنا حاتم»
    _, routes = parse("SD-HD0485")
    upper = ("HN02209", "HN08536", "HN04155", "HN02069")  # Hatim, Abu Hazra, Ubada ibn al-Walid, Jabir
    assert routes == sorted((t,) + upper for t in ("HN08228", "HN08056", "HN03607"))


def test_bi_hadha_then_qala_an_is_a_variant_not_a_hop(parse):
    # Sunan Abi Dawud 640: «عن محمد بن زيد بهذا الحديث، قال: عن أم سلمة»: the isnad is the earlier
    # one (Muhammad ibn Zayd from his mother from Umm Salama); no hop Muhammad ibn Zayd -> Umm Salama
    res, routes = parse("SD-HD0640")
    assert res.partial and routes == [("HN06716", "HN05544", "HN04420", "HN06976")]


def test_bi_mana_isnadihi_is_partial(parse):
    # Sunan Abi Dawud 1035: «عن الزهري بمعنى إسناده وحديثه»
    res, routes = parse("SD-HD1035")
    assert res.partial and {r[-1] for r in routes} == {"HN07272"}


# ------------------------------------------------------------------ parallel routes after a Companion

def test_wa_an_after_the_companion_joins_where_the_dictionaries_say(parse):
    # Sahih al-Bukhari 932: «حدثنا حماد بن زيد عن عبد العزيز عن أنس، وعن يونس عن ثابت عن أنس»
    res, routes = parse("SB-HD0932")
    assert routes == sorted([("HN07426", "HN02491", "HN04574", "HN00720"),
                             ("HN07426", "HN02491", "HN08616", "HN02009", "HN00720")])
    assert via(res, "HN08616", "HN02491") == "attested"  # the text does not name Yunus's student


def test_wa_waki_after_the_companion(parse):
    # Sunan an-Nasa'i 967: «أنبأنا سفيان ... عن أبي هريرة، ووكيع عن سفيان عن أيوب بن موسى ...»
    _, routes = parse("SN-HD0968")
    assert routes == sorted([("HN00927", "HN03443", "HN00774", "HN05637", "HN04396"),
                             ("HN00927", "HN08160", "HN03436", "HN00774", "HN05637", "HN04396")])


def test_second_chain_of_the_compiler_after_the_companion(parse):
    # Sahih al-Bukhari 2905: «... عن علي، حدثنا قبيصة، حدثنا سفيان، عن سعد بن إبراهيم ...»
    res, routes = parse("SB-HD2905")
    upper = ("HN03436", "HN03236", "HN04858", "HN05722")
    assert routes == sorted([("HN07426", "HN08271") + upper, ("HN06454",) + upper])
    assert res.hops[("HN06454", "COMPILER")].kind == "heard"


def test_narrator_named_again_with_a_second_teacher(parse):
    # Sunan Ibn Majah 670: «عن الأعمش عن إبراهيم عن عبد الله، والأعمش عن أبي صالح عن أبي هريرة»
    _, routes = parse("IM-HD0670")
    assert routes == sorted([("HN05313", "HN00538", "HN03629", "HN00902", "HN05079"),
                             ("HN05313", "HN00538", "HN03629", "HN02840", "HN04396")])


def test_parallel_route_that_would_splice_is_left_out(parse):
    # Sunan Abi Dawud 1820: «أبو عوانة عن أبي بشر عن عطاء عن يعلى بن أمية، وهشيم عن الحجاج عن عطاء
    # عن صفوان بن يعلى عن أبيه»: Ata' goes on differently in the two chains; joining them would draw
    # Abu Bishr > Ata' > Safwan, which neither states
    _, routes = parse("SD-HD1820")
    assert routes == [("HN07232", "HN08153", "HN02138", "HN05625", "HN08543")]


def test_wa_an_on_a_narrator_shared_by_other_routes_is_left_out(parse):
    # Sahih Muslim 2314a: only Ishaq's route says «وعن عمرو عن محمد بن علي عن جابر»; Sufyan is also on
    # Amr al-Naqid's route, which must not gain Amr ibn Dinar
    _, routes = parse("SM-HD6023")
    assert not any("HN06123" in r for r in routes)


# ------------------------------------------------------------------ narrative isnads

def test_man_in_the_story_who_tells_is_a_teacher(parse):
    # Sahih al-Bukhari 2068: «قال: ذكرنا عند إبراهيم الرهن في السلم، فقال: حدثني الأسود عن عائشة»
    res, routes = parse("SB-HD2068")
    assert routes == [("HN07625", "HN05260", "HN03629", "HN00902", "HN01146", "HN04049")]
    assert via(res, "HN00902", "HN03629") == "story"


def test_companion_hears_from_a_successor_in_a_story(parse):
    # Sahih al-Bukhari 2832: Sahl: «رأيت مروان بن الحكم جالسا في المسجد ... فأخبرنا أن زيد بن ثابت»
    _, routes = parse("SB-HD2832")
    assert routes == [("HN04581", "HN00823", "HN03891", "HN07272", "HN03672", "HN07399", "HN03131")]


def test_companion_addressed_in_the_question_is_the_source(parse):
    # Sahih Muslim 178b: «عن عبد الله بن شقيق، قال: قلت لأبي ذر: لو رأيت رسول الله ... قال أبو ذر»
    res, routes = parse("SM-HD0444")
    assert {r[-2:] for r in routes} == {("HN04861", "HN02187")}
    assert via(res, "HN02187", "HN04861") == "story"


def test_kin_word_is_the_co_narrator_conjunction(parse):
    # Sahih al-Bukhari 3088: «عن أبيه وعمه عبيد الله بن كعب، عن كعب»
    _, routes = parse("SB-HD3088")
    lower = ("HN01494", "HN05223", "HN07272", "HN04427")
    assert routes == sorted([lower + ("HN05027", "HN06603"), lower + ("HN05428", "HN06603")])


@pytest.mark.parametrize("hid,expected", [
    # Sunan an-Nasa'i 2821b: «سمعت يحيى، وسمعت أبا عاصم، قالا: حدثنا ابن جريج»
    ("SN-HD2824", sorted([("HN06171", t, "HN05223", "HN01302", "HN04002", "HN04883", "HN03121")
                          for t in ("HN08271", "HN01494")])),
    # Sahih al-Bukhari 2979: «أخبرني أبي، وحدثتني أيضا فاطمة، عن أسماء»
    ("SB-HD2979", sorted([("HN05315", "HN02484", "HN08055", x, "HN00553") for x in ("HN05594", "HN06386")])),
])
def test_repeated_hearing_verb_lists_a_co_narrator(parse, hid, expected):
    assert parse(hid)[1] == expected


def test_or_doubt_is_not_a_teacher_step(parse):
    # Sahih Muslim 2032c: «أن عبد الرحمن بن كعب بن مالك، أو عبد الله بن كعب، أخبره عن أبيه كعب»
    res, _ = parse("SM-HD5298")
    assert ("HN05027", "HN04470") not in res.hops


def test_co_teacher_of_the_compiler_is_not_a_story_teacher(parse):
    # Sahih al-Bukhari 2661: «حدثنا أبو الربيع سليمان بن داود، وأفهمني بعضه أحمد، حدثنا فليح»:
    # Ahmad helped al-Bukhari, he did not teach Abu al-Rabi'
    res, _ = parse("SB-HD2661")
    assert ("HN00425", "HN03583") not in res.hops
