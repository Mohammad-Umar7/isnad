"""The verification gate: does this quotation's wording occur in the collections?

It checks wording and source, never authenticity: a report being in a
collection is not a grading, and the result says so. Where sunnah.com prints
a named scholar's grade (the four Sunan), the result carries it with the
scholar's name; ISNAD grades nothing itself.

Language models produce fluent, plausible "hadith" that no collection
contains, and attach real-sounding sources to them. The gate answers one
narrow question deterministically, with no model involved:

  Does the quoted wording occur in a report in the indexed collections, and
  does that report's chain resolve in the graph?

Three verdicts, and only three:

  VERIFIED   the wording occurs in a stored report (same language) and the
             report has at least one complete chain in the graph
  ALTERED    a stored report matches most of the quotation closely, but words
             were added, dropped or changed; the gate shows exactly which
  NOT_FOUND  no report in the indexed collections carries this wording

NOT_FOUND never means "fabricated": the store holds six collections, and
absence from them proves nothing about any other book. And a word-level diff
is only computed between texts in the same language. A paraphrase or a
different translation is reported as such, with the closest candidates, but
not diffed, because a translator's wording is not an alteration.

The gate always returns the stored text verbatim. A caller (an agent, a UI)
must render that field, never its own rewording.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from .arabic import fold
from .store import Store, shared

VERIFIED, ALTERED, NOT_FOUND = "VERIFIED", "ALTERED", "NOT_FOUND"

_ARABIC = re.compile(r"[؀-ۿ]")
_EN_STOP = set(
    "a an the and or of to in on for with by from at as is was were be been are it its this that these those "
    "he she they them his her their him i me my we our you your said say says saying upon unto who whom which "
    "what when then there so not no do did does has have had will would shall should may might can could".split()
)
_AR_STOP = {"و", "في", "من", "علي", "الي", "عن", "ان", "قال", "ما", "لا", "يا", "ثم", "فقال", "قالت", "او", "اذا", "لم", "قد"}


@dataclass
class Tok:
    show: str  # as written in the source or the quote
    norm: str  # compared form


# English translations of the same text differ in the honorific and in
# "Apostle" / "Messenger" (older and newer editions of one translation):
# neither is an alteration of the hadith, so neither counts as a change.
_EN_SAME = {"apostle": "messenger", "apostles": "messengers"}
_EN_SKIP = {"pbuh", "saw", "saws", "swt"}


def _tokens(text: str, lang: str) -> list[Tok]:
    out = []
    for raw in (text or "").split():
        if lang == "ar":
            norm = fold(raw)
        else:
            norm = re.sub(r"[^a-z0-9]", "", raw.lower().replace("’", "'").replace("'", ""))
            if norm.endswith("s") and norm[:-1] in _EN_SAME:  # "Apostle's" -> "apostles"
                norm = norm[:-1]
            norm = _EN_SAME.get(norm, norm)
            if norm in _EN_SKIP:
                continue
        if norm:
            out.append(Tok(raw, norm))
    return out


def detect_language(text: str) -> str:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "en"
    return "ar" if sum(1 for c in letters if _ARABIC.match(c)) / len(letters) > 0.3 else "en"


def _search_query(toks: list[Tok], lang: str, n: int = 14) -> str:
    stop = _AR_STOP if lang == "ar" else _EN_STOP
    seen, words = set(), []
    for t in toks:
        if t.norm in stop or len(t.norm) < 2 or t.norm in seen:
            continue
        seen.add(t.norm)
        words.append(t.norm)
    # prefer longer, rarer-looking words; keep order stable
    ranked = sorted(words, key=lambda w: -len(w))[:n]
    return " ".join(w for w in words if w in ranked)


def _align(q: list[Tok], src: list[Tok]) -> dict:
    sm = SequenceMatcher(None, [t.norm for t in q], [t.norm for t in src], autojunk=False)
    blocks = [b for b in sm.get_matching_blocks() if b.size]
    matched = sum(b.size for b in blocks)
    longest = max((b.size for b in blocks), default=0)
    coverage = matched / len(q) if q else 0.0
    # Anchor the window on runs of 3+ words so a stray common pair ("ila
    # Allah") far down the source cannot stretch it.
    anchors = [b for b in blocks if b.size >= min(3, longest)] or blocks
    if anchors:
        lo, hi = anchors[0].b, anchors[-1].b + anchors[-1].size
    else:
        lo = hi = 0
    window = hi - lo
    return {"sm": sm, "matched": matched, "longest": longest, "coverage": coverage,
            "contiguous": longest / len(q) if q else 0.0, "window": (lo, hi),
            "precision": matched / window if window else 0.0}


def _diff(q: list[Tok], src: list[Tok], sm: SequenceMatcher, window: tuple[int, int]) -> list[dict]:
    """Word-level edit script from the stored text (inside the matched window)
    to the quotation: what the quotation keeps, adds, drops or changes."""
    lo, hi = window
    sm2 = SequenceMatcher(None, [t.norm for t in src[lo:hi]], [t.norm for t in q], autojunk=False)
    ops = []
    for tag, i1, i2, j1, j2 in sm2.get_opcodes():
        source = " ".join(t.show for t in src[lo + i1 : lo + i2])
        quote = " ".join(t.show for t in q[j1:j2])
        op = {"equal": "same", "insert": "added", "delete": "dropped", "replace": "changed"}[tag]
        ops.append({"op": op, "source": source, "quote": quote})
    return ops


def _chain_summary(db: Store, hid: str) -> dict:
    row = db.one(
        "MATCH (h:Hadith {id: $id}) OPTIONAL MATCH (h)-[:VERSION_OF]->(f:Family) "
        "OPTIONAL MATCH (h)-[:ROOT {route: 0}]->(root:Narrator) "
        "RETURN h.routes AS routes, f.id AS family, f.size AS versions, f.collections AS collections, "
        "root.name_en AS first_transmitter", id=hid)
    paths = db.query("trace_routes", id=hid)
    row = row or {}
    row["chain"] = paths[0]["names"] if paths else []
    row["resolved"] = bool(paths)
    return row


def verify(quote: str, store: Store | None = None, limit: int = 25) -> dict:
    db = store or shared()
    quote = (quote or "").strip().strip('"“”«»').strip()
    lang = detect_language(quote)
    q = _tokens(quote, lang)
    base = {"quote": quote, "language": lang}
    if len(q) < 4:
        return {**base, "verdict": NOT_FOUND, "reason": "Too short to check: give at least four words of the text."}

    terms = _search_query(q, lang)
    if lang == "ar":
        hits = db.query("search_matn_ar", q=terms, limit=limit)
        field = "matn_fold"
    else:
        hits = db.query("search_text_en", q=terms, limit=limit)
        field = "text_en"

    scored = []
    for h in hits:
        src = _tokens(h[field] or "", lang)
        a = _align(q, src)
        scored.append((a["coverage"] * 0.7 + a["contiguous"] * 0.3, h, src, a))
    scored.sort(key=lambda x: -x[0])
    candidates = [{"id": h["id"], "label": h["label"], "coverage": round(a["coverage"], 3),
                   "contiguous": round(a["contiguous"], 3)} for _, h, _, a in scored[:5]]

    scope = ("the Arabic texts of the six collections in this store" if lang == "ar"
             else "the English translations in this store, which cover Sahih al-Bukhari and Sunan Abi Dawud "
                  "only (for the other four books, quote the Arabic)")
    if not scored or scored[0][3]["matched"] < 4 or scored[0][3]["coverage"] < 0.5:
        return {**base, "verdict": NOT_FOUND, "searched": scope, "candidates": candidates,
                "reason": (f"No report in {scope} carries this wording. This does not show that the text is "
                           "fabricated, only that it cannot be presented as sourced from these collections.")}

    _, best, src, a = scored[0]
    full = db.one("MATCH (h:Hadith {id: $id}) RETURN h.text_en AS text_en, h.text_ar AS text_ar, "
                  "h.matn_start AS ms, h.matn_end AS me, h.collection AS collection, h.url AS url, "
                  "h.cite_url AS cite_url, h.shamela AS shamela, h.type AS type", id=best["id"])
    stored = full["text_en"] if lang == "en" else (
        full["text_ar"][full["ms"]:full["me"]] if full["ms"] is not None and full["ms"] >= 0 else full["text_ar"])
    chain = _chain_summary(db, best["id"])
    from .analysis import SPEAKER, grading_text, report_grades  # local: analysis imports nothing from here
    grades = report_grades(best["id"], db)
    match = {"id": best["id"], "label": best["label"], "stored_text": stored, "language": lang,
             "coverage": round(a["coverage"], 3), "url": full["url"], "cite_url": full["cite_url"],
             "shamela": full["shamela"], "type": full["type"], "speaker": SPEAKER.get(full["type"] or "none"),
             "grades": grades, "grading": grading_text(full["collection"], grades), **chain}

    exact = a["contiguous"] >= 0.97 or (a["coverage"] >= 0.98 and a["precision"] >= 0.95)
    if exact and chain["resolved"]:
        return {**base, "verdict": VERIFIED, "match": match, "candidates": candidates,
                "reason": (f"The wording occurs in {best['label']}, whose chain resolves in the graph "
                           f"({chain['routes']} route(s), first transmitter {chain['first_transmitter']}). "
                           "This confirms the wording and its source, not the report's authenticity: "
                           f"{match['grading']}")}
    if exact:
        return {**base, "verdict": ALTERED, "match": match, "candidates": candidates, "diff": [],
                "reason": f"The wording occurs in {best['label']}, but its chain does not resolve in the graph."}

    # ALTERED needs the quotation to reproduce a stretch of the stored text
    # nearly word for word (high precision inside the matched window) with
    # additions or changes. Loose overlap is what a paraphrase or another
    # translation looks like: say so and point at the real text, no diff.
    if not (a["coverage"] >= 0.6 and a["precision"] >= 0.8 and a["matched"] >= 6 and a["longest"] >= 5):
        return {**base, "verdict": NOT_FOUND, "searched": scope, "candidates": candidates,
                "closest": match,
                "reason": (f"No stored text carries this wording closely enough to verify it. It may paraphrase "
                           f"or translate {best['label']} differently; quote that report's stored text instead "
                           "of this wording.")}

    diff = _diff(q, src, a["sm"], a["window"])
    added = [d["quote"] for d in diff if d["op"] in ("added", "changed") and d["quote"]]
    return {**base, "verdict": ALTERED, "match": match, "candidates": candidates, "diff": diff,
            "reason": (f"Closest report is {best['label']} ({a['coverage']:.0%} of the quotation's words, in "
                       f"order), but the quotation differs from the stored text"
                       + (f": it adds or changes {', '.join(repr(x) for x in added[:3])}." if added else "."))}
