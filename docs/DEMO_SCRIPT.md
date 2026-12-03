# Demo video script (1:58)

Screen recording of the live explorer at 1920×1080 (browser full screen,
<https://mohammad-umar7.github.io/isnad/>), plus one terminal shot. Voice-over
lines are what to say; the right column is what is on screen. Rehearse once
with the page already loaded so Relate has finished indexing.

| time | say | show |
|---|---|---|
| 0:00 | "Ask a chatbot for a hadith and you'll get one. Fluent, sourced, confident. Sometimes it's in no collection at all." | Galaxy slowly rotating. |
| 0:08 | "Twelve centuries ago, scholars solved this for human narrators with a graph discipline: the isnad, the chain of who heard what from whom." | Hover a few bright stars; tooltips show names. |
| 0:16 | "ISNAD puts that discipline into Relate. 34,457 reports from the six canonical books, 6,786 narrators, every hop of every chain. Running right here, in this browser tab, on Relate's WebAssembly build." | Point at the status bar: "Relate 1.4.0 (WebAssembly) · 46,472 nodes …". |
| 0:28 | "Here's a quote an AI gave me." | Verify tab → click **Test: words added (English)** → **Verify against the graph**. |
| 0:32 | "ALTERED. The closest real report is Sahih al-Bukhari 1, and the gate shows exactly what the AI added: 'who fasts on Monday', 'double'. No model involved. Relate's fulltext search, then a word-by-word alignment." | Verdict card with red highlights. |
| 0:44 | "A made-up sentence? Not found. Never 'fabricated': six books are not every book." | Click **Test: made-up text** → **Verify against the graph** → NOT FOUND. |
| 0:50 | "Now trace the real one." | Click **Trace its transmission in 3D →**. Tower flies in. |
| 0:54 | "Fifteen versions across all six books. Each ring is a generation. Look at the neck: four generations carried by one narrator each, then it fans out, up to seventeen. Critics call that gharib: rare, not weak. Al-Bukhari opens his book with it." | Rotate the tower; point at the neck and the gold pivot rings; open **Narrators at each generation** (1, 1, 1, 1 … 17). |
| 1:08 | "Chain surgery. Remove Yahya ibn Sa'id..." | Under **Remove one narrator**, click **Yahya ibn Sa'id al-Ansari**. Tower goes dark. HUD: **0 / 15**. |
| 1:14 | "...and nothing survives. Remove Malik instead..." | Click **Malik ibn Anas al-Asbahi**. HUD: **11 / 15**. |
| 1:20 | "...eleven of fifteen survive. Bottleneck versus redundancy: one Cypher query on Relate, in milliseconds." | Zoom on the status bar: `chain_surgery · 15 rows · … ms in Relate`. |
| 1:26 | "And who graded it? ISNAD never grades: every grade carries its scholar's name. Abu Dawud 4104: al-Albani says authentic, Zubair Ali Za'i weak, and Abu Dawud himself calls the chain mursal. Pick any scholar and see his grade and his reasons." | Explore tab → type `abu dawud 4104` → **Trace**. Point at **Scholars differ**, open the **Scholar** dropdown, pick **Zubair Ali Za'i**, open **his reasons and source**. |
| 1:40 | "Every view is a Cypher file, and the same files run in Python, the CLI, an MCP server for agents, and the relate binary itself." | Cypher tab → **Run in the browser** on `transmission_breadth`; cut to a terminal running `isnad surgery "bukhari 1" --remove "Yahya ibn Sa'id al-Ansari"` (ends "0 of 15 versions keep a complete route"). |
| 1:48 | "So an agent can't quote a hadith it can't trace. One MCP tool: verify_quote." | Terminal or Claude Code calling `verify_quote` (or the README section). |
| 1:54 | "ISNAD. Don't trust the quotation. Trace the transmission." | Galaxy, logo. Stop at 1:58. |

## Shots to capture in advance

* The explorer loaded and idle on the galaxy (no loader on screen).
* Terminal: `isnad surgery "bukhari 1" --remove "Yahya ibn Sa'id al-Ansari"` and
  `relate query --read-only -d data/isnad --param family=F-SB-HD0001 --param remove=HN08272 < queries/chain_surgery.cypher`.
* Optional: Claude Code with the ISNAD MCP server, asked to verify the altered quote.

## Notes

* Keep it under 2:00 (the rules cap the video at two minutes).
* Say "research aid, not a religious authority" if there is room; the README covers it.
