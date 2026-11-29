"""Integration tests against the committed Relate store (data/isnad/).

These pin the facts the demo relies on, so a rebuild that breaks them fails
loudly instead of quietly changing the story."""

from isnad import analysis as A


def test_store_counts(store):
    s = A.stats(store)
    assert s["reports"] == 34457
    assert s["narrators"] == 6786
    assert s["attested_links"] > 20000


def test_bukhari_1_chain(store):
    t = A.trace("bukhari 1", store)
    names = [n["name"] for n in t["routes"][0]["narrators"]]
    assert names[:4] == ["Umar ibn al-Khattab al-Adawi", "Alqama ibn Waqqas al-Utwari",
                         "Muhammad ibn Ibrahim al-Qurashi", "Yahya ibn Sa'id al-Ansari"]
    assert names[-1] == "al-Bukhari"
    assert all(h["evidence"] in ("attested", "compiler") for h in t["routes"][0]["hops"])


def test_bukhari_1_family_spans_all_six_books(store):
    b = A.breadth("SB-HD0001", store)
    # 15: the 14 parallel versions plus Muslim's "with this isnad" record
    # (SM-HD4928), which shares Muslim 1907a's wording and adds 8 routes
    assert len(b["versions"]) == 15
    assert b["collections"] == ["IM", "JT", "SB", "SD", "SM", "SN"]


def test_bukhari_1_is_gharib_through_yahya(store):
    b = A.breadth("SB:1", store)
    assert b["profile"] == "gharib"
    assert [p["name"] for p in b["pivots"]][-1] == "Yahya ibn Sa'id al-Ansari"
    widest = max(l["breadth"] for l in b["layers"])
    assert widest >= 10  # the fan-out after Yahya


def test_surgery_bottleneck_vs_redundancy(store):
    yahya = A.surgery("bukhari 1", "Yahya ibn Sa'id al-Ansari", store)
    assert yahya["surviving"] == 0 and yahya["total"] == 15
    malik = A.surgery("bukhari 1", "Malik ibn Anas", store)
    assert malik["removed"]["name"].startswith("Malik ibn Anas")
    assert malik["surviving"] == 11 and malik["total"] == 15


def test_dependence_is_consistent_with_surgery(store):
    d = A.dependence("Yahya ibn Sa'id al-Ansari", store)
    assert d["sole_dependence"] <= d["touched"]
    assert d["sole_dependence"] > 400


def test_name_order_matters(store):
    assert A.resolve_narrator("Malik ibn Anas", store)["name"].startswith("Malik ibn Anas")
    assert A.resolve_narrator("Anas ibn Malik", store)["name"].startswith("Anas ibn Malik")
    assert A.resolve_narrator("مالك بن أنس", store)["name"].startswith("Malik ibn Anas")


def test_report_resolution(store):
    # citable (sunnah.com) numbers first; the source's Shamela number on request
    assert A.report("Sahih Muslim 1907a", store)["id"] == "SM-HD4927"
    assert A.report("muslim 1907", store)["id"] == "SM-HD4927"
    assert A.report("muslim shamela 4927", store)["id"] == "SM-HD4927"
    assert A.report("muslim 4927", store)["id"] == "SM-HD4927"  # no Abd al-Baqi 4927: Shamela
    assert A.report("nasai 3437", store)["id"] == "SN-HD3467"
    assert A.report("tirmidhi 1647", store)["id"] == "JT-HD1647"


def test_labels_are_citable(store):
    """A label must be a number readers can look up: Sahih Muslim and an-Nasa'i
    are labelled in sunnah.com's numbering, never Shamela's."""
    r = A.report("SM-HD7292", store)
    assert r["label"] == "Sahih Muslim 2905a" and r["shamela"] == "7292"
    assert r["cite_url"] == "https://sunnah.com/muslim:2905a"
    assert A.report("SB-HD0001", store)["label"] == "Sahih al-Bukhari 1"
    # 17 reports match no sunnah.com entry (empty or garbled texts in the
    # source); they must say whose numbering they carry, never pose as citable
    rows = store.run("MATCH (h:Hadith) WHERE h.cite IS NULL RETURN h.label AS label")
    assert len(rows) <= 20, f"{len(rows)} reports have no citable number"
    assert all(", source no. " in r["label"] or ", Shamela no. " in r["label"] for r in rows)
