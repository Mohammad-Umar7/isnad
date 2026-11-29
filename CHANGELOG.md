# Changelog

## 0.4.0 · 2026-11-29 · three named graders, 499 chains corrected by hand, 17 agent tools

* Grades by al-Albani and Hafiz Zubair Ali Za'i for every report of the
  four Sunan, verbatim from the page each report was taken from
  (islamicurdubooks.com), beside the Darussalam edition's; "scholars differ"
  where they disagree; Za'i's own reasons one click away. Al-Albani's two
  sources agree on 99.9%; where they do not, both are shown with their site.
* 499 chains corrected by hand from the Arabic
  (`data/references/chain_corrections.json`, each with the words it rests
  on and a test): 491 rebuilt, 9 namesakes retagged, 57 with a hop the text
  does not state removed; 5 misread narrator dates corrected. Story-framed
  chains stopping short of their Companion: 309 → 24; links the dates rule
  out: 23 / 26 → 18 / 6.
* MCP: `get_report`, `report_grades`, `search_by_topic`, `report_versions`,
  `scholars_differ`, `transmission_path`, `shared_links` (17 tools).
* Explorer: one grade card for every scholar, the same for a report
  (al-Albani, Za'i, Darussalam, the compiler's own note) and for a narrator
  (Ibn Hajar, al-Dhahabi): the grade in his words, a plain gloss, a link to
  where it is printed, and his reasons one click away.
* Docs: counts from the new build (46,584 nodes, 660,781 relationships,
  44,927 routes, 821 tests); reports without any chain are 446, not 342.

## 0.3.0 · 2026-11-29 · named grades, Ibn Hajar's generations, a calmer explorer

* Report grades for the four Sunan, always with the scholar's name: al-Albani
  (Sunan Abi Dawud) and the Darussalam edition (al-Tirmidhi, an-Nasa'i, Ibn
  Majah), as sunnah.com prints them, matched by text to the very entry
  (18,340 grades; `pipeline/sunnah_grades.py`). Stored as
  `(:Hadith)-[:GRADED]->(:Critic)`, also in the browser graph.
* The compiler's own remark after a report, verbatim (4,418 reports:
  al-Tirmidhi's "hasan sahih", Abu Dawud's "this is mursal" …), shown under
  the grade.
* Chains: a teacher's note inside the chain («قال أبو بكر: حدثنا …») no longer
  ends it, parallel routes after a Companion are read where the text or the
  dictionaries say where they join, and narrative chains reach their
  Companion; 6 hops drawn from wording variants removed. 188 reports
  changed, all read, a random 20 checked against the Arabic (20 correct).
* Citations: 14 corrected (a record matched to a repeat elsewhere in the
  book, sunnah.com's own mistyped numbers), Muslim's two-letter sub-numbers
  linked to their own entry.
* Generations are Ibn Hajar's twelve wherever the narrator is linked to his
  entry (the source differed for 11%): Bukhari 1 is gharib at generations 1,
  2, 4 and 5.
* Verify: a description instead of a quotation ("asma bint abu bakr face
  and hands") lists the reports that share its words; text typed into the
  Explore box is checked in Verify.
* Explorer: legend folded by default, a shorter narrator card with the rest
  under "More", the generation chart folded, era names on the tower,
  plain-language hop checks, the honorific ﷺ drawn in one web font.
* Graph counts in the docs corrected (46,583 nodes, 625,663 relationships).

## 0.2.0 · 2026-11-29 · accuracy audit

Full write-up with before and after figures: [docs/AUDIT.md](docs/AUDIT.md).

* Every report cited by its sunnah.com number, matched by Arabic text
  (99.95%); Sahih Muslim and an-Nasa'i no longer show Shamela numbers as
  citations.
* Chains read from the Arabic isnad (`pipeline/isnad_parse.py`):
  co-narrators, tahwil, corroborations, mu'allaq citations and "with this
  isnad" records. Hand-read sample: 22 of 72 wrong before; fresh sample
  after: 34 correct, 1 minor, 1 source tagging error of 36.
* Narrator grades: Companions only when the text affirms it, negation
  guards, "critics disagree" for mixed verdicts; dates as intervals with
  Ibn Hajar's chosen year; 8 wrong identity links vetoed.
* Chronology flags only on stated hops and on every recorded opinion: 190
  → 23.
* Report families rebuilt without chain text or stock phrases: 3,653 →
  5,218, largest 60 → 25. Bukhari 1 now has 15 versions (0 of 15 without
  Yahya ibn Sa'id, 11 of 15 without Malik ibn Anas).
* English text only where it matches the same hadith on sunnah.com.
* Verify tab: checks wording and source, never authenticity; every result
  says whose words they are and what a collection's inclusion means.
* Explorer: fitted 3D framing (also on phones), folding legend, readable
  tower labels, the Prophet's light above marfu' reports, faint
  reconstructed hops, narrator cards with date spreads and link confidence.

## 0.1.0 · 2026-11-29

First public version, built for the Relate by Neo4j Hackathon.

### Graph
* Relate store in directory mode: 34,457 reports, 6,786 narrators, 3,653
  report families, 39,088 routes, 212,694 transmission hops, 29,964 teacher →
  student links.
* Narrator linking across SemanticHadith and AR-Sanad with a graph vote
  (93.4% of chain positions linked).
* Tahwil repair: 3,850 flattened chains split into 8,927 routes, including
  routes that converge on a narrator named twice.
* Evidence levels (attested / recurrent / recorded) and chronology checks
  (190 impossible links) on every link.
* Route identity: every route stored complete with its own `ROOT {route}`;
  loops from appended corroborations cut, partial routes rooted.
* `THROUGH` route membership for one-hop dependence queries.

### Engine
* 15 named Cypher queries shared by every surface.
* Verification gate: VERIFIED / ALTERED (word diff) / NOT_FOUND; paraphrases
  are never diffed.
* `isnad` CLI, MCP server (10 tools), agent skill, optional Claude agent demo.

### Explorer
* Relate WebAssembly in a Web Worker, loaded in stages.
* 3D narrator galaxy and 3D chain tower with chain surgery and hop checks.
* Deployed to GitHub Pages; single-file `isnad.rl` attached to the release.
