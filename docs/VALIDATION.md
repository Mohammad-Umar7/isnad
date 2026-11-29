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

* **Route identity (automated, every route).** All 39,088 routes walk exactly
  one path from their own root to their compiler, following a single route
  id (`tests/test_route_identity.py`, run in CI). No query can splice two
  branches into an unrecorded path.
* **Worked tahwil cases (hand-checked against the Arabic isnad).** Sunan
  an-Nasa'i 75 (three routes from Yahya ibn Sa'id), Sunan an-Nasa'i 3437 (Shamela 3467)
  (two routes through Malik), Sunan Ibn Majah 4227 (al-Layth and Yazid ibn
  Harun, both from Yahya), Sahih Muslim 2905a (Shamela 7292; al-Layth named twice), and
  Sahih al-Bukhari 7 (corroborations appended to the chain). Each is
  reproduced by `isnad trace` and the first four are unit tests in
  `tests/test_routes.py`.
* **Not yet done:** a random-sample review of reconstructed routes against
  the Arabic text. Route repair uses generation order and the dictionaries'
  teacher lists; it is reported as reconstruction (`reconstructed: true`),
  not as verified transmission.

## 3. Cross-surface agreement

* The Python package, the CLI, the MCP server and the official `relate`
  binary run the same `.cypher` files; CI runs the query pack on the
  official Relate 1.4.0 CLI and checks the Bukhari 1 surgery result
  (0 of 14 versions without Yahya ibn Sa'id).
* `tests/test_graph.py` checks the path-based surgery query against the
  `THROUGH` membership edges for every narrator on the Bukhari 1 family.
* The browser gate proves a VERIFIED report's chain by running
  `trace_routes.cypher` on Relate WebAssembly before answering.
