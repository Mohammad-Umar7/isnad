# Changelog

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
  → 24.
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
