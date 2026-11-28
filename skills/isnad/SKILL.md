---
name: isnad
description: Check hadith quotations and trace their chains of transmission with the ISNAD Relate graph. Use before presenting any text as a hadith, or when asked who transmitted a report, whether two narrators could have met, or which versions of a report depend on one narrator.
---

# ISNAD

ISNAD is a Relate graph of 34,457 reports from the six canonical hadith
collections: every chain hop, 6,786 narrators with classical grades, and the
evidence for each teacher → student link. It lives in `data/isnad/` of this
repository.

## Before quoting a hadith

Run the gate on the exact words and quote only what it returns:

```bash
isnad --json verify "<the exact quotation>"
```

* `VERIFIED`: quote `match.stored_text` verbatim and cite `match.label`.
* `ALTERED`: report the `diff` entries marked `added`/`changed`, give the stored text.
* `NOT_FOUND`: say it cannot be presented as sourced from these collections.
  Never call it fabricated.

## Tracing transmission

```bash
isnad trace "bukhari 1"                       # routes, hop evidence, chronology
isnad breadth "bukhari 1"                      # narrators per generation, pivots
isnad surgery "bukhari 1" --remove "Malik ibn Anas"
isnad depends "Abu Hurayra"                    # reports resting on one narrator
isnad narrator "Sufyan ibn Uyayna"             # grades with critic and work
```

## Raw Cypher

The named queries in `queries/*.cypher` run unchanged with the Relate CLI:

```bash
relate query --read-only -d data/isnad --param id=SB-HD0001 < queries/trace_routes.cypher
```

Labels: `Hadith`, `Narrator`, `Family`, `Collection`, `Compiler`, `Critic`,
`City`. Relationships: `TRANSMITTED {hadith, route}`, `TAUGHT {evidence,
chronology}`, `THROUGH {routes, on_all_routes}`, `VERSION_OF`, `PARALLEL`,
`ROOT`, `GRADED {raw, rank}`, `LIVED_IN`, `DIED_IN`, `TRAVELLED_TO`.

Grades belong to the critic who gave them. Structural results describe the
recorded chains, never authenticity. ISNAD is a research aid, not a religious
authority.
