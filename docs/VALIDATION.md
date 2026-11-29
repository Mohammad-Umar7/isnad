# Validation

Coverage is not precision. This page records what was checked by hand, how,
and by whom, so the numbers elsewhere can be weighed.

## 1. Narrator links (100-link sample)

**Sample.** `validation/sample_links.py` draws a seeded (2026), stratified
random sample of 50 high-confidence and 50 medium-confidence links from
`data/derived/narrator_links.jsonl`. The drawn rows, with both sources'
names, generations, death years and places, are in
`validation/narrator_links_sample.tsv`.

**Review.** Each pair was judged against the two sources' own records:
does the dictionary entry name the same person (ism, father, lineage or
known alternative names), in a compatible generation, with compatible death
years? Verdicts and a one-line reason per link are in
`validation/narrator_links_review.tsv`.

| | correct | ambiguous | wrong |
|---|---:|---:|---:|
| high confidence (50) | 48 | 2 | 0 |
| medium confidence (50) | 41 | 9 | 0 |
| **all (100)** | **89** | **11** | **0** |

*Ambiguous* means the two records cannot settle it: very common names with no
distinguishing lineage in one source ("Muhammad ibn Abd al-Rahman",
"Zakariyya ibn Yahya"), a disputed name order the dictionary itself records,
or a spelling variant (Umar / Ammar ibn Mu'adh). None of the 100 links was
found to join two different people. Ambiguity is concentrated in the
medium tier, which is why the explorer and CLI show every grade with its
link confidence.

**Who reviewed.** The review was done by the project's AI assistant (Claude)
reading both sources' records, during the build, not by a specialist in
*'ilm al-rijal*. It is a check of internal consistency between two
independent datasets, not a scholarly verification of identities. The
sample and verdicts are published so anyone can re-check them; corrections
are welcome as issues.

## 2. Routes

* **Hand-read samples against the Arabic isnad.** Before the chains were
  re-read from the text, a seeded sample of 72 reports (12 per book, seed 11)
  had 22 wrong chains, mostly co-narrators drawn as teacher and student and
  closing notes drawn as routes. After the rewrite
  (`pipeline/isnad_parse.py`) the same sample has none wrong, and a fresh
  sample of 36 (seed 12), not used to tune the rules, has 34 correct, 1 minor
  and 1 wrong (a narrator the source itself tags as the wrong man). Details
  in [AUDIT.md](AUDIT.md).
* **Corpus validators (automated, every route, in CI).**
  `tests/test_route_validators.py`: no narrator placed above someone two or
  more generations earlier, every route that is not *muʿallaq* ends at a
  plausible teacher of its compiler, and ten gold reports (among them Sunan
  an-Nasa'i 2440 with two Companion roots, Sahih al-Bukhari 7 with one route
  and three corroborations, Sahih Muslim 1907b's eight inherited routes).
* **Route identity (automated, every route).** All 44,742 routes walk exactly
  one path from their own root to their compiler, following a single route
  id (`tests/test_route_identity.py`). No query can splice two branches into
  an unrecorded path.
* **Worked tahwil cases.** Sunan an-Nasa'i 75 (three routes from Yahya ibn
  Sa'id), Sunan an-Nasa'i 3437 (Shamela 3467; two routes through Malik),
  Sunan Ibn Majah 4227 (al-Layth and Yazid ibn Harun, both from Yahya) and
  Sahih Muslim 2905a (Shamela 7292; al-Layth named twice) are reproduced by
  `isnad trace`.
* Hops the parser could not read from the text (the dictionaries' teacher
  lists, generation order or an elliptical tahwil decided them: 624 of 244,250) are marked
  `reconstructed`, and drawn faint in the tower.

## 3. Cross-surface agreement

* The Python package, the CLI, the MCP server and the official `relate`
  binary run the same `.cypher` files; CI runs the query pack on the
  official Relate 1.4.0 CLI and checks the Bukhari 1 surgery result
  (0 of 15 versions without Yahya ibn Sa'id).
* `tests/test_graph.py` checks the path-based surgery query against the
  `THROUGH` membership edges for every narrator on the Bukhari 1 family.
* The browser gate proves a VERIFIED report's chain by running
  `trace_routes.cypher` on Relate WebAssembly before answering.
