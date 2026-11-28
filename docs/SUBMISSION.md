# Devpost submission

## Project name

ISNAD: Transmission Integrity Engine

## Elevator pitch (under 200 characters)

34,457 hadith as a Relate graph of who heard what from whom. An agent can't quote a hadith it can't trace: the gate shows what an AI added, and chain surgery shows whom the evidence rests on.

## Links

* Live demo (Relate WASM in the browser): https://mohammad-umar7.github.io/isnad/
* Bukhari 1 deep link: https://mohammad-umar7.github.io/isnad/#SB-HD0001
* Code: https://github.com/Mohammad-Umar7/isnad (topics `relate`, `relate-neo4j-hackathon`)
* Single-file store: https://github.com/Mohammad-Umar7/isnad/releases/tag/v0.1.0
* Video: (add the YouTube link)

## About the project

### Inspiration

Ask a chatbot for a hadith and it will give you one, fluent and sourced, and
sometimes it exists in no collection. Twelve centuries ago hadith critics
faced fabrication by people and built a discipline against it: every report
travels with its *isnad*, the chain of who heard it from whom, and critics
check the transmitters, whether they could have met, and whether the report
travels by more than one route. That is graph analysis, done by hand. Michael
Hunger's Relate ideas collection calls it "a domain the graph industry has
never entered". We entered it, and pointed it at AI.

### What it does

* **Verification gate.** Paste a quotation (Arabic or English). ISNAD finds
  the closest stored report with Relate fulltext search, aligns it word by
  word and answers VERIFIED, ALTERED (showing exactly which words were added
  or changed) or NOT FOUND, never "fabricated". No model is involved, and
  agents can only render the stored text it returns.
* **Chain tower (3D).** Every route of every version of a report across the
  six books. Each ring is a generation; a stage carried by one narrator
  collapses into a visible neck. Edges are coloured by evidence: attested in
  the biographical dictionaries, recurring across collections, or recorded
  only, and red when the recorded dates make a hop impossible.
* **Chain surgery.** Remove a narrator and the tower recolours from the routes
  that survive. Sahih al-Bukhari 1: remove Yahya ibn Sa'id and 0 of 14
  versions survive; remove Malik ibn Anas and 10 of 14 do.
* **Narrator galaxy (3D).** 6,786 narrators: generation as distance from the
  centre, region of residence as the arm, reports carried as size.
* **Agents.** An MCP server (`verify_quote`, `trace_chain`, `chain_surgery`,
  ...), Relate's own `relate serve --mcp`, an agent skill, and an optional
  Claude agent whose quotations are rendered from the gate.

### How we built it

* A pipeline parses SemanticHadith KG v2 (34,457 reports, 204,792 chain
  positions) and AR-Sanad (18,298 dictionary entries with Ibn Hajar's and
  al-Dhahabi's grades, dates, places and teacher lists).
* **Graph-based entity resolution** links the two narrator tables: attribute
  scoring, then a vote from the transmission graph itself (if X heard from Y,
  X's dictionary entry should list Y). 5,658 narrators linked, 93.4% of chain
  positions covered.
* **Report families** from matn similarity across books (3,653 families).
* **Tahwil repair:** 3,850 chains that merged several routes are split into
  8,927 routes using generation order and the teacher lists.
* Everything lands in one **Relate store in directory mode** (Parquet shards,
  committed to git). Every analysis is a `.cypher` file; the Python package,
  CLI, MCP server, browser and the `relate` binary run the same files.
* The explorer runs **Relate's WebAssembly build in a Web Worker**, loads
  44,902 nodes in seconds and renders with three.js and bloom.

### Challenges

* SemanticHadith flattens multi-route isnads into one sequence, inventing hops.
  We caught it when the graph claimed al-Layth heard from Ibn Umar, who died
  twenty years before al-Layth was born, and built the repair, verified
  against the Arabic texts.
* "Malik ibn Anas" is not "Anas ibn Malik": name resolution had to respect word
  order and Arabic compound names.
* Staying academically honest: no authenticity verdicts, "recurrent" instead
  of "corroborated", paraphrases not called alterations, *gharib* only where
  every version passes through the stage.

### Accomplishments

* The graph independently flags 190 chronologically impossible links, such as
  Qatada (born ~60 AH) hearing from Abu Hurayra (died 57 AH), which classical
  critics also treat as broken.
* One query pack shared by every surface, and route identity proven: all
  39,088 routes walk exactly one recorded path. 44 tests run in CI against
  the committed store.
* A zero-install live demo with real Relate, not a mock.

### What we learned

Relate's quantified path patterns make "walk this one report's chain" a single
pattern, and storing route membership as a relationship (`THROUGH`) turned a
corpus-wide surgery query from a timeout into 3 ms. Modelling the question
beats tuning the query.

### What's next

More collections (the CC0 Riwayat corpus has 925K reports), Shi'i
collections, a reviewer UI for narrator links, and the gate as a drop-in
guardrail for any agent that touches religious text.

## Built with

relate · cypher · webassembly · mcp · python · javascript · three.js · github-pages · anthropic-claude

## AI and third-party disclosure

* New project started 28 November 2026; no earlier code.
* Idea: "The Isnad Engine" in Michael Hunger's public Relate ideas collection.
* Data: SemanticHadith KG v2, AR-Sanad (see DATA_LICENSES.md).
* AI tools: development was AI-assisted (Claude Code for implementation,
  ChatGPT for critique of the idea and design). The verification gate uses no
  model. The optional agent demo calls Claude (`claude-opus-5-5`) with the
  judge's own API key in `.env`.
* Relate capabilities: embedded Python library, WebAssembly build, CLI, MCP,
  Cypher 25 quantified path patterns, fulltext `SEARCH`, directory store.

## Submission checklist (from the hackathon page)

- [x] Project description: the use case, and what connects to what
- [x] Public GitHub repo with a README on how to set up and use it
- [x] GitHub topic `relate` (and `relate-neo4j-hackathon`)
- [x] Persistent Relate store: `data/isnad/` (plus `isnad.rl` in the release)
- [x] Working code with Relate actually running (CLI, Python, WASM, MCP)
- [ ] Demo video, 1 to 2 minutes (script in docs/DEMO_SCRIPT.md)
