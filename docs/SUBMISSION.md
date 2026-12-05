# Devpost submission

## Project name

ISNAD: Transmission Integrity Engine

## Elevator pitch (under 200 characters)

34,457 hadith as a Relate graph of who heard what from whom. An agent can't quote a hadith it can't trace: the gate shows what an AI added, and chain surgery shows whom the evidence rests on.

## Links

* Live demo (Relate WASM in the browser): https://mohammad-umar7.github.io/isnad/
* Bukhari 1 deep link: https://mohammad-umar7.github.io/isnad/#SB-HD0001
* Code: https://github.com/Mohammad-Umar7/isnad (topics `relate`, `relate-neo4j-hackathon`)
* Single-file store: https://github.com/Mohammad-Umar7/isnad/releases/tag/v0.4.0
* Video (1:58): https://youtu.be/4AtIeen3akE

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
  agents can only render the stored text it returns. A reader who describes
  a hadith instead of quoting it ("asma bint abu bakr face and hands") gets
  the reports that share those words.
* **Named grades, never our own.** Every report of the four Sunan carries
  al-Albani's and Hafiz Zubair Ali Za'i's grades (verbatim from the page the
  report was taken from, Za'i's reasons included) and the Darussalam
  edition's, side by side with "scholars differ" where they disagree, plus
  the compiler's own remark from the book. A scholar dropdown shows one
  scholar's grade at a time, or why he has none. Abu Dawud 4104: authentic
  for al-Albani, weak for Za'i, and *mursal* for Abu Dawud himself. For
  al-Bukhari and Muslim the card names who calls the report Sahih: the
  compiler, and the scholars who accepted the whole book.
* **Chain tower (3D).** Every route of every version of a report across the
  six books. Each ring is a generation; a stage carried by one narrator
  collapses into a visible neck. Edges are coloured by evidence: attested in
  the biographical dictionaries, recurring across collections, or recorded
  only, and red when the recorded dates make a hop impossible.
* **Chain surgery.** Remove a narrator and the tower recolours from the routes
  that survive. Sahih al-Bukhari 1: remove Yahya ibn Sa'id and 0 of 15
  versions survive; remove Malik ibn Anas and 11 of 15 do.
* **Narrator galaxy (3D).** 6,786 narrators: generation as distance from the
  centre, region of residence as the arm, reports carried as size.
* **Agents.** An MCP server with 17 tools (`verify_quote`, `report_grades`,
  `trace_chain`, `chain_surgery`, `transmission_path`, `scholars_differ`,
  ...), Relate's own `relate serve --mcp`, an agent skill, and an optional
  Claude agent whose quotations are rendered from the gate.

### How we built it

* A pipeline parses SemanticHadith KG v2 (34,457 reports, 204,792 chain
  positions) and AR-Sanad (18,298 dictionary entries with Ibn Hajar's and
  al-Dhahabi's grades, dates, places and teacher lists).
* **Graph-based entity resolution** links the two narrator tables: attribute
  scoring, then a vote from the transmission graph itself (if X heard from Y,
  X's dictionary entry should list Y). 5,668 narrators linked, 94.0% of chain
  positions covered.
* **Report families** from matn similarity across books (5,218 families),
  never from chain text or stock phrases.
* **Chains read from the Arabic isnad:** co-narrators ("A and B told us"),
  tahwil routes, narrators named after the text (stored as corroborations,
  never hops) and "with this isnad" records, 44,927 routes in all; 491
  chains the checks still flagged were corrected by hand from the Arabic.
* **Citable numbers:** every report matched to its sunnah.com entry by its
  Arabic text (99.95%), so "Sahih Muslim 2905a" is what readers can look up.
* Everything lands in one **Relate store in directory mode** (Parquet shards,
  committed to git). Every analysis is a `.cypher` file; the Python package,
  CLI, MCP server, browser and the `relate` binary run the same files.
* The explorer runs **Relate's WebAssembly build in a Web Worker**, loads
  46,000+ nodes in seconds and renders with three.js and bloom.

### Challenges

* SemanticHadith flattens every isnad into one sequence of names, which
  invents hops: co-narrators become teacher and student, closing notes
  become routes. A first repair by generation order was not enough: our own
  audit found about one chain in five still wrong. So ISNAD now parses the
  Arabic isnad itself, joining names by the words between them.
* Sahih Muslim and an-Nasa'i in the source use the Shamela numbering, so
  "Sahih Muslim 7292" cited a number that does not exist on sunnah.com. Every
  report is now matched to its sunnah.com entry by its text.
* "Malik ibn Anas" is not "Anas ibn Malik": name resolution had to respect word
  order and Arabic compound names.
* Staying academically honest: no authenticity verdicts of our own (every
  grade carries the name of the scholar who gave it and the site that prints
  it, and conflicts are shown, never resolved), "recurrent" instead of
  "corroborated", paraphrases not called alterations, *gharib* only where
  every version passes through the stage, "critics disagree" instead of a
  favourable rank.

### Accomplishments

* An accuracy audit before submission ([docs/AUDIT.md](AUDIT.md)): every
  reference number and Arabic text checked against sunnah.com, chains
  re-read from the Arabic (hand-read samples: 22 of 72 wrong before; a fresh
  sample of 36 after: 34 correct, 1 minor, 1 source error), narrator grades
  and dates corrected, report families rebuilt. Before and after figures are
  published, including what is still imperfect.
* The graph flags 18 links that the chains' own text states and every
  recorded date rules out, such as Ibrahim al-Nakha'i narrating from Ibn
  Mas'ud, which the classical critics also call *mursal*.
* One query pack shared by every surface, and route identity proven: all
  44,927 routes walk exactly one path. 821 tests; 783 of them run in CI against the
  committed store (the rest need the raw sources), including validators over
  every route.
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
* Data: SemanticHadith KG v2, AR-Sanad, report grades as printed on
  sunnah.com and islamicurdubooks.com (see DATA_LICENSES.md).
* AI tools: development was AI-assisted (Claude Code for implementation,
  ChatGPT for critique of the idea and design). The verification gate uses no
  model. The optional agent demo calls Claude (`claude-opus-5-5`) with the
  judge's own API key in `.env`.
* Demo video: screen recordings of the live site and of ChatGPT calling the
  ISNAD MCP server; narration voiced with ElevenLabs (AI voice) from our own
  script; assembled with HyperFrames with Claude Code's help. No music.
* Relate capabilities: embedded Python library, WebAssembly build, CLI, MCP,
  Cypher 25 quantified path patterns, fulltext `SEARCH`, directory store.

## Submission checklist (from the hackathon page)

- [x] Project description: the use case, and what connects to what
- [x] Public GitHub repo with a README on how to set up and use it
- [x] GitHub topic `relate` (and `relate-neo4j-hackathon`)
- [x] Persistent Relate store: `data/isnad/` (plus `isnad.rl` in the release)
- [x] Working code with Relate actually running (CLI, Python, WASM, MCP)
- [x] Demo video, 1 to 2 minutes: https://youtu.be/4AtIeen3akE
