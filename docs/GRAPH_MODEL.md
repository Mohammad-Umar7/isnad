# Graph model

One Relate store, `data/isnad/` (directory mode), holds the whole graph:
45,016 nodes and 574,257 relationships.

```mermaid
graph LR
  H[Hadith<br/>34,457] -- IN_COLLECTION --> C[Collection<br/>6]
  P[Compiler<br/>6] -- COMPILED --> C
  H -- VERSION_OF --> F[Family<br/>3,653]
  H -- PARALLEL --> H
  H -- "ROOT {route}" --> N[Narrator<br/>6,786]
  H -- "THROUGH {routes}" --> N
  N -- "TRANSMITTED {hadith, route}" --> N
  N -- "TRANSMITTED {hadith, route}" --> P
  N -- "TAUGHT {evidence, chronology}" --> N
  N -- "GRADED {raw, rank}" --> K[Critic<br/>2]
  N -- LIVED_IN / DIED_IN / TRAVELLED_TO --> Y[City<br/>106]
```

## Nodes

| label | count | key properties |
|---|---:|---|
| `Hadith` | 34,457 | `id` (SB-HD0001), `ref` (SB:1), `label`, `text_ar`, `matn_start/end`, `matn_fold`, `text_en`, `family`, `routes`, `reconstructed`, `grade_ar` (Abu Dawud) |
| `Narrator` | 6,786 | `id` (HN08272), `name_en`, `name_ar`, `popular_name`, `generation`, `death_year`, `birth_year`, `rank_ibn_hajar`, `grade_ibn_hajar`, `rank_dhahabi`, `grade_dhahabi`, `city`, `link_confidence`, `versions` |
| `Family` | 3,653 | `id` (F-SB-HD0001), `size`, `collections` |
| `Collection` | 6 | `code`, `name`, `name_ar`, `compiler`, `died_ah` |
| `Compiler` | 6 | `id` (COMPILER:SB), `name` |
| `Critic` | 2 | `id` (ibn_hajar, dhahabi), `name`, `work` |
| `City` | 106 | `key`, `name`, `lat`, `lon`, `kind` |

## Relationships

| type | count | meaning |
|---|---:|---|
| `TRANSMITTED` | 212,694 | one hop of one recorded route, teacher → student (or → compiler), with `hadith`, `route`, `pos`, `reconstructed` |
| `THROUGH` | 198,946 | report → narrator, with the indices of the report's routes the narrator sits on and `on_all_routes` |
| `TAUGHT` | 29,964 | every hop aggregated per pair: `versions`, `collections`, `evidence` (attested / recurrent / recorded), `chronology`, `gap_years` |
| `ROOT` | 39,088 | report → the first transmitter of each route (`route` id); a report can have several Companions as roots |
| `VERSION_OF` | 14,995 | report → its family of parallel versions |
| `PARALLEL` | 23,355 | report → report with matn overlap: `containment`, `jaccard`, `shared`, `cross_collection` |
| `IN_COLLECTION` | 34,457 | report → collection |
| `GRADED` | 10,039 | narrator → critic, with the critic's words (`raw`) and the mapped `rank` |
| `LIVED_IN` / `DIED_IN` / `TRAVELLED_TO` | 8,659 / 1,251 / 803 | recorded places |
| `COMPILED` | 6 | compiler → collection |

## Why these shapes

* **`TRANSMITTED` keeps the report and the route on the edge** (`hadith`,
  `route`). Every route carries its complete set of hops, shared trunk
  included, and starts at its own `ROOT {route}`, so a quantified path
  pattern walks exactly one recorded route and can never splice two:
  `(root) (()-[r:TRANSMITTED WHERE r.hadith = $id AND r.route = k]->())+ (:Compiler)`.
  A test checks that all 39,088 route ids walk exactly one path.
* **`TAUGHT` is the network view** of the same hops: one edge per pair, the
  place to hang evidence and chronology without repeating them 200K times.
* **`THROUGH` is a precomputed membership edge** for one question asked
  often: does every route of this report pass through this narrator? It
  turns a corpus-wide surgery query from a multi-second path search into a
  one-hop traversal (3 ms), and a test checks it agrees with the path query.
* **Grades are edges to a `Critic`**, not just properties, because a grade is
  a person's judgement: the graph keeps who said it and where.

## In the browser

The explorer loads the same labels and relationship types into Relate's
WebAssembly build (narrators, reports with Arabic text, families, roots,
`TAUGHT`), plus `TRANSMITTED` hops for a report family when it is opened,
and runs the same `queries/*.cypher` files.
