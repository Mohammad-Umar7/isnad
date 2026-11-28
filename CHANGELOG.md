# Changelog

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
