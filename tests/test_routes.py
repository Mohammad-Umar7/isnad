"""Routes are read from the Arabic isnad (pipeline/isnad_parse.py).

These tests need no data files: each builds a few narrators and an isnad in
the source's own format (tagged names set off by two spaces) and checks the
routes the parser reads from it. The corpus-wide checks and the worked
reports live in tests/test_route_validators.py.
"""

import isnad_parse as P

NARRATORS = {
    # id: (name, generation, death year)
    "A1": ("الحميدي عبد الله بن الزبير", 10, 219),
    "A2": ("سفيان بن عيينة", 8, 198),
    "A3": ("محمد بن مسلم بن شهاب الزهري", 4, 124),
    "A4": ("عروة بن الزبير", 3, 94),
    "A5": ("عائشة بنت أبي بكر", 1, 57),
    "B1": ("زهير بن حرب", 10, 234),
    "B2": ("مالك بن عبد الواحد أبو غسان المسمعي", 10, 230),
    "B3": ("معاذ بن هشام", 8, 200),
    "B4": ("قتادة بن دعامة", 4, 117),
    "B5": ("أنس بن مالك", 1, 93),
    "C1": ("قتيبة بن سعيد", 10, 240),
    "C2": ("الليث بن سعد", 7, 175),
    "C3": ("محمد بن رمح", 10, 242),
    "C4": ("نافع مولى ابن عمر", 3, 117),
    "C5": ("عبد الله بن عمر", 1, 73),
    "D1": ("أبو بكر بن أبي شيبة", 10, 235),
    "D2": ("يزيد بن هارون", 9, 206),
    "D3": ("يحيى بن سعيد الأنصاري", 6, 143),
    "D4": ("محمد بن إبراهيم التيمي", 5, 120),
    "E1": ("الحكم بن نافع أبو اليمان", 10, 222),
    "E2": ("شعيب بن أبي حمزة", 7, 162),
    "E3": ("عبيد الله بن عبد الله بن عتبة", 3, 98),
    "E4": ("عبد الله بن عباس", 1, 68),
    "E5": ("صالح بن كيسان", 4, 140),
    "E6": ("يونس بن يزيد", 7, 159),
    "E7": ("معمر بن راشد", 7, 154),
    "F1": ("محمد بن حاتم", 10, 235),
    "F2": ("شبابة بن سوار", 9, 206),
    "F3": ("ورقاء بن عمر", 7, 160),
    "G1": ("الضحاك بن مخلد أبو عاصم", 9, 212),
    "G2": ("حيوة بن شريح", 7, 158),
    "G3": ("عائذ الله أبو إدريس الخولاني", 2, 80),
    "G4": ("أبو ثعلبة الخشني", 1, 75),
    "HN02905": ("ربيعة بن يزيد الدمشقي", 4, 123),
    "J1": ("عبد العزيز بن صهيب", 4, 130),
}

ATTESTED = {("C2", "C1"), ("C2", "C3"), ("D3", "D2"), ("D3", "C2"), ("E5", "A2")}


def context():
    nar = {}
    for i, (name, gen, died) in NARRATORS.items():
        parts = name.split(" أبو ")
        nar[i] = {"id": i, "name_ar": name, "popular_name": name, "generation": gen, "death_year": died,
                  "teknonym": ("أبو " + parts[1]) if len(parts) > 1 else None}
    forms = {i: P.name_forms(n) for i, n in nar.items()}
    return P.Context(nar, forms, lambda t, s: (t, s) in ATTESTED)


CTX = context()


def parse(text, ids, hid="SB-HD9999"):
    res = P.parse_report(hid, text, ids, CTX)
    return res, [tuple(r) for r in P.routes_of(res)]


def test_linear_isnad():
    text = ("حَدَّثَنَا  الْحُمَيْدِيُّ  ، قَالَ : حَدَّثَنَا  سُفْيَانُ  ، عَنِ  الزُّهْرِيِّ  ، عَنْ  عُرْوَةَ  ، "
            "عَنْ  عَائِشَةَ  ، قَالَتْ : قَالَ رَسُولُ اللَّهِ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ : \" كَذَا \" .")
    res, routes = parse(text, ["A1", "A2", "A3", "A4", "A5"])
    assert routes == [("A5", "A4", "A3", "A2", "A1")]
    assert res.hops[("A1", P.COMPILER)].kind == "heard"
    assert not res.partial and not res.corroborations


def test_co_narrators_are_siblings_not_teacher_and_student():
    text = ("حَدَّثَنَا  زُهَيْرُ بْنُ حَرْبٍ  ،  وَأَبُو غَسَّانَ  ، قَالَا : حَدَّثَنَا  مُعَاذٌ  ، عَنْ  قَتَادَةَ  ، "
            "عَنْ  أَنَسٍ  ، أَنَّ النَّبِيَّ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ قَالَ : \" كَذَا \" .")
    res, routes = parse(text, ["B1", "B2", "B3", "B4", "B5"], "SM-HD9999")
    assert sorted(routes) == [("B5", "B4", "B3", "B1"), ("B5", "B4", "B3", "B2")]
    assert ("B2", "B1") not in res.hops and ("B1", "B2") not in res.hops


def test_tahwil_converges_on_the_narrator_named_again():
    # Sahih Muslim 7292: "Qutayba from al-Layth; ha; Ibn Rumh from al-Layth, from Nafi'"
    text = ("حَدَّثَنَا  قُتَيْبَةُ بْنُ سَعِيدٍ  ، حَدَّثَنَا  لَيْثٌ  . ح وحَدَّثَنِي  مُحَمَّدُ بْنُ رُمْحٍ  ، "
            "أَخْبَرَنَا  اللَّيْثُ  ، عَنْ  نَافِعٍ  ، عَنِ  ابْنِ عُمَرَ  ، أَنَّهُ سَمِعَ رَسُولَ اللَّهِ صَلَّى اللَّهُ "
            "عَلَيْهِ وَسَلَّمَ يَقُولُ : \" كَذَا \" .")
    res, routes = parse(text, ["C1", "C2", "C3", "C2", "C4", "C5"], "SM-HD9999")
    assert sorted(routes) == [("C5", "C4", "C2", "C1"), ("C5", "C4", "C2", "C3")]
    assert not any(h.reconstructed for h in res.hops.values())


def test_dual_verb_after_tahwil_joins_both_routes():
    # Sunan Ibn Majah 4227: "... Yazid ibn Harun; ha; ... al-Layth, qala: Yahya told us"
    text = ("حَدَّثَنَا  أَبُو بَكْرِ بْنُ أَبِي شَيْبَةَ  ، حَدَّثَنَا  يَزِيدُ بْنُ هَارُونَ  . ح وحَدَّثَنَا  "
            "مُحَمَّدُ بْنُ رُمْحٍ  ، أَنْبَأَنَا  اللَّيْثُ بْنُ سَعْدٍ  ، قَالَا : أَنْبَأَنَا  يَحْيَى بْنُ سَعِيدٍ  ، "
            "أَنَّ  مُحَمَّدَ بْنَ إِبْرَاهِيمَ  أَخْبَرَهُ ، قَالَ : قَالَ رَسُولُ اللَّهِ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ .")
    res, routes = parse(text, ["D1", "D2", "C3", "C2", "D3", "D4"], "IM-HD9999")
    assert sorted(routes) == [("D4", "D3", "C2", "C3"), ("D4", "D3", "D2", "D1")]
    assert res.hops[("D3", "D2")].via == "convergence"


def test_corroborations_after_the_matn_are_not_hops():
    # Sahih al-Bukhari 7: "rawahu Salih ibn Kaysan wa Yunus wa Ma'mar an al-Zuhri"
    text = ("حَدَّثَنَا  أَبُو الْيَمَانِ  ، أَخْبَرَنَا  شُعَيْبٌ  ، عَنِ  الزُّهْرِيِّ  ، أَخْبَرَنِي  "
            "عُبَيْدُ اللَّهِ بْنُ عَبْدِ اللَّهِ  ، أَنَّ  عَبْدَ اللَّهِ بْنَ عَبَّاسٍ  أَخْبَرَهُ ، قَالَ : قَالَ رَسُولُ "
            "اللَّهِ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ : \" كَذَا وَكَذَا \" . رَوَاهُ  صَالِحُ بْنُ كَيْسَانَ  ،  "
            "وَيُونُسُ  ،  وَمَعْمَرٌ  ، عَنِ  الزُّهْرِيِّ  .")
    res, routes = parse(text, ["E1", "E2", "A3", "E3", "E4", "E5", "E6", "E7", "A3"])
    assert routes == [("E4", "E3", "A3", "E2", "E1")]
    cor = {c["narrator"]: c["converges_on"] for c in res.corroborations}
    assert cor == {"E5": "A3", "E6": "A3", "E7": "A3"}
    assert all(c["kind"] == "corroboration" for c in res.corroborations)
    assert not any(x in ("E5", "E6", "E7") for hop in res.hops for x in hop)


def test_bukhari_wa_qala_is_muallaq():
    text = ("وَقَالَ  اللَّيْثُ  ، عَنْ  نَافِعٍ  ، عَنِ  ابْنِ عُمَرَ  ، عَنِ النَّبِيِّ صَلَّى اللَّهُ عَلَيْهِ "
            "وَسَلَّمَ : \" كَذَا \" .")
    res, routes = parse(text, ["C2", "C4", "C5"])
    assert routes == [("C5", "C4", "C2")]
    assert res.hops[("C2", P.COMPILER)].kind == "muallaq"


def test_bi_hadha_al_isnad_is_partial():
    text = "وحَدَّثَنِيهِ  مُحَمَّدُ بْنُ حَاتِمٍ  ، حَدَّثَنَا  شَبَابَةُ  ، حَدَّثَنِي  وَرْقَاءُ  ، بِهَذَا الإِسْنَادِ ."
    res, routes = parse(text, ["F1", "F2", "F3"], "SM-HD9999")
    assert routes == [("F3", "F2", "F1")]
    assert res.partial


def test_narrator_lost_at_a_broken_anchor_is_restored():
    # Sahih al-Bukhari 5488: the source dropped Rabi'a ibn Yazid at a broken link
    text = ("حَدَّثَنَا  أَبُو عَاصِمٍ  ، عَنْ  حَيْوَةَ بْنِ شُرَيْحٍ  ، قَالَ : سَمِعْتُ a href=\"RawyDetails.php?"
            "RawyID=2905\"> رَبِيعَةَ بْنَ يَزِيدَ الدِّمَشْقِيَّ  ، قَالَ : أَخْبَرَنِي  أَبُو إِدْرِيسَ  ، قَالَ : "
            "سَمِعْتُ  أَبَا ثَعْلَبَةَ  ، يَقُولُ : أَتَيْتُ رَسُولَ اللَّهِ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ .")
    res, routes = parse(text, ["G1", "G2", "G3", "G4"])
    assert routes == [("G4", "G3", "HN02905", "G2", "G1")]
    assert any(m.restored for m in res.mentions)


def test_a_questioner_in_the_story_is_not_a_transmitter():
    # Sunan Abi Dawud 1519: "an Abd al-Aziz ibn Suhayb, qala: sa'ala Qatadatu Anasan"
    text = ("حَدَّثَنَا  مُعَاذٌ  ، عَنْ  عَبْدِ الْعَزِيزِ بْنِ صُهَيْبٍ  ، قَالَ : سَأَلَ  قَتَادَةُ   أَنَسًا  : "
            "أَيُّ دَعْوَةٍ كَانَ يَدْعُو بِهَا رَسُولُ اللَّهِ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ أَكْثَرُ ؟")
    res, routes = parse(text, ["B3", "J1", "B4", "B5"], "SD-HD9999")
    assert routes == [("B5", "J1", "B3")]
    assert ("B4", "J1") not in res.hops


def test_clean_text_repairs_entities_and_anchors():
    text, anchors = P.clean_text('قَالَ : &quot; كَذَا &quot; سَمِعْتُ a href="RawyDetails.php?RawyID=2905"> رَبِيعَةَ')
    assert "&quot;" not in text and "RawyDetails" not in text
    assert list(anchors.values()) == [2905]


# ------------------------------------------------------------------ notes, parallel routes, stories

PROPHET = "، قَالَتْ : قَالَ رَسُولُ اللَّهِ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ : \" كَذَا \" ."


def test_teacher_naming_his_wording_does_not_end_the_isnad():
    # Muslim's «كلاهما عن سفيان، قال أبو بكر: حدثنا ابن عيينة، عن الزهري ...» (Sahih Muslim 368a)
    text = ("حَدَّثَنَا  أَبُو بَكْرِ بْنُ أَبِي شَيْبَةَ  ،  وَزُهَيْرُ بْنُ حَرْبٍ  كِلَاهُمَا ، عَنْ  سُفْيَانَ  ، "
            "قَالَ أَبُو بَكْرٍ : حَدَّثَنَا ابْنُ عُيَيْنَةَ ، عَنِ  الزُّهْرِيِّ  ، عَنْ  عُرْوَةَ  ، عَنْ  عَائِشَةَ  " + PROPHET)
    res, routes = parse(text, ["D1", "B1", "A2", "A3", "A4", "A5"], "SM-HD9999")
    assert sorted(routes) == [("A5", "A4", "A3", "A2", "B1"), ("A5", "A4", "A3", "A2", "D1")]
    assert not res.corroborations


def test_gloss_on_a_name_does_not_end_the_isnad():
    # «عن الزهري، قال أبو عبد الله: هو محمد بن مسلم، عن عروة» (Sunan Ibn Majah 2835)
    text = ("حَدَّثَنَا  الْحُمَيْدِيُّ  ، حَدَّثَنَا  سُفْيَانُ  ، عَنِ  الزُّهْرِيِّ  ، قَالَ أَبُو عَبْدِ اللَّهِ : "
            "هُوَ مُحَمَّدُ بْنُ مُسْلِمٍ ، عَنْ  عُرْوَةَ  ، عَنْ  عَائِشَةَ  " + PROPHET)
    res, routes = parse(text, ["A1", "A2", "A3", "A4", "A5"])
    assert routes == [("A5", "A4", "A3", "A2", "A1")]


def test_bi_hadha_al_isnad_then_a_name_stays_a_variant():
    # «بهذا الإسناد، وقال: عن ابن عمر»: the upper chain is the earlier one's
    text = ("وحَدَّثَنِيهِ  مُحَمَّدُ بْنُ حَاتِمٍ  ، حَدَّثَنَا  شَبَابَةُ  ، حَدَّثَنِي  وَرْقَاءُ  ، بِهَذَا الإِسْنَادِ ، "
            "وَقَالَ : عَنِ  ابْنِ عُمَرَ  .")
    res, routes = parse(text, ["F1", "F2", "F3", "C5"], "SM-HD9999")
    assert routes == [("F3", "F2", "F1")] and res.partial
    assert ("C5", "F3") not in res.hops


def test_narrator_named_again_after_the_companion_opens_a_route():
    # «عن الزهري عن عروة عن عائشة، والزهري عن عبيد الله عن ابن عباس» (Sunan Ibn Majah 670)
    text = ("حَدَّثَنَا  الْحُمَيْدِيُّ  ، حَدَّثَنَا  سُفْيَانُ  ، عَنِ  الزُّهْرِيِّ  ، عَنْ  عُرْوَةَ  ، عَنْ  عَائِشَةَ  ،  "
            "وَالزُّهْرِيُّ  ، عَنْ  عُبَيْدِ اللَّهِ بْنِ عَبْدِ اللَّهِ  ، عَنِ  ابْنِ عَبَّاسٍ  " + PROPHET)
    res, routes = parse(text, ["A1", "A2", "A3", "A4", "A5", "A3", "E3", "E4"])
    assert sorted(routes) == [("A5", "A4", "A3", "A2", "A1"), ("E4", "E3", "A3", "A2", "A1")]


def test_wa_an_after_the_companion_needs_the_dictionary():
    # «عن عائشة، وعن صالح بن كيسان عن عبيد الله عن ابن عباس» (Sahih al-Bukhari 932): the text does
    # not name Salih's student; the dictionaries list him as Sufyan's teacher (reconstructed)
    tail = ("، عَنْ  عُبَيْدِ اللَّهِ بْنِ عَبْدِ اللَّهِ  ، عَنِ  ابْنِ عَبَّاسٍ  " + PROPHET)
    head = ("حَدَّثَنَا  الْحُمَيْدِيُّ  ، حَدَّثَنَا  سُفْيَانُ  ، عَنِ  الزُّهْرِيِّ  ، عَنْ  عُرْوَةَ  ، "
            "عَنْ  عَائِشَةَ  ، وَعَنْ  ")
    res, routes = parse(head + "صَالِحِ بْنِ كَيْسَانَ  " + tail, ["A1", "A2", "A3", "A4", "A5", "E5", "E3", "E4"])
    assert sorted(routes) == [("A5", "A4", "A3", "A2", "A1"), ("E4", "E3", "E5", "A2", "A1")]
    assert res.hops[("E5", "A2")].via == "attested" and res.hops[("E5", "A2")].reconstructed
    # no dictionary evidence for Yunus ibn Yazid: the route is left out, not guessed
    res, routes = parse(head + "يُونُسَ  " + tail, ["A1", "A2", "A3", "A4", "A5", "E6", "E3", "E4"])
    assert routes == [("A5", "A4", "A3", "A2", "A1")]
    assert not any("E6" in hop for hop in res.hops)


def test_man_in_the_story_who_tells_is_a_teacher():
    # «قال: ذكرنا عند إبراهيم ...، فقال: حدثني الأسود» (Sahih al-Bukhari 2068)
    text = ("حَدَّثَنَا  مُعَاذٌ  ، عَنْ  عَبْدِ الْعَزِيزِ بْنِ صُهَيْبٍ  ، قَالَ : ذَكَرْنَا عِنْدَ  قَتَادَةَ  أَمْرَ "
            "الصَّلَاةِ ، فَقَالَ : حَدَّثَنِي  أَنَسٌ  ، أَنَّ رَسُولَ اللَّهِ صَلَّى اللَّهُ عَلَيْهِ وَسَلَّمَ قَالَ : \" كَذَا \" .")
    res, routes = parse(text, ["B3", "J1", "B4", "B5"], "SD-HD9999")
    assert routes == [("B5", "B4", "J1", "B3")]
    assert res.hops[("B4", "J1")].via == "story"


def test_kin_word_is_the_co_narrator_conjunction():
    # «عن أبيه وعمه عبيد الله بن كعب، عن كعب» (Sahih al-Bukhari 3088)
    text = ("حَدَّثَنَا  الْحُمَيْدِيُّ  ، حَدَّثَنَا  سُفْيَانُ  ، عَنِ  الزُّهْرِيِّ  ، عَنْ  عُرْوَةَ  ، وَأَخُوهُ  "
            "عُبَيْدُ اللَّهِ بْنُ عَبْدِ اللَّهِ  ، عَنْ  عَائِشَةَ  " + PROPHET)
    res, routes = parse(text, ["A1", "A2", "A3", "A4", "E3", "A5"])
    assert sorted(routes) == [("A5", "A4", "A3", "A2", "A1"), ("A5", "E3", "A3", "A2", "A1")]
    assert ("E3", "A4") not in res.hops
