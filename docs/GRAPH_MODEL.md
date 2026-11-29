# Graph model

One Relate store, `data/isnad/` (directory mode), holds the whole graph:
46,584 nodes and 660,781 relationships.

```mermaid
graph LR
  H[Hadith<br/>34,457] -- IN_COLLECTION --> C[Collection<br/>6]
  P[Compiler<br/>6] -- COMPILED --> C
  H -- VERSION_OF --> F[Family<br/>5,218]
  H -- PARALLEL --> H
  H -- "ROOT {route}" --> N[Narrator<br/>6,786]
  H -- "THROUGH {routes}" --> N
  N -- "TRANSMITTED {hadith, route}" --> N
  N -- "TRANSMITTED {hadith, route}" --> P
  N -- "TAUGHT {evidence, chronology}" --> N
  N -- "GRADED {raw, rank}" --> K[Critic<br/>5]
  H -- "GRADED {grade}" --> K
  N -- LIVED_IN / DIED_IN / TRAVELLED_TO --> Y[City<br/>106]
```

## Nodes

| label | count | key properties |
|---|---:|---|
| `Hadith` | 34,457 | `id` (SB-HD0001), `label` (the citable sunnah.com number, "Sahih Muslim 2905a"), `cite`, `cite_url`, `ref` / `number` / `shamela` (the source's own numbering), `type` (marfu / mawquf / maqtu / qudsi, as the source marks it), `text_ar`, `matn_start/end`, `matn_fold`, `no_matn`, `text_en` (only where checked against sunnah.com), `compiler_note` (the compiler's own remark after the report, verbatim: "qala Abu Dawud: hadha mursal ..."), `family`, `routes`, `reconstructed` |
| `Narrator` | 6,786 | `id` (HN08272), `name_en`, `name_ar`, `popular_name`, `generation` (Ibn Hajar's tabaqa where the narrator is linked to his entry, else the source's; `generation_sh` keeps the source's, `generation_source` says which), `death_year` (the dictionary's chosen opinion), `death_min/max` and `birth_min/max` (every recorded opinion), `death_year_source`, `rank_ibn_hajar`, `mixed_ibn_hajar`, `disputed_ibn_hajar`, `name_en_exact`, `name_en_disambig`, `grade_ibn_hajar`, `rank_dhahabi`, `grade_dhahabi`, `city`, `link_confidence`, `versions` |
| `Family` | 5,218 | `id` (F-SB-HD0001), `size`, `collections`, `companions`, `attached` ("with this isnad" records) |
| `Collection` | 6 | `code`, `name`, `name_ar`, `compiler`, `died_ah` |
| `Compiler` | 6 | `id` (COMPILER:SB), `name` |
| `Critic` | 5 | `id` (ibn_hajar, dhahabi: grade narrators; albani, zubair_ali_zai, darussalam: grade reports of the four Sunan, as sunnah.com and islamicurdubooks.com print them), `name`, `work`, `grades` |
| `City` | 106 | `key`, `name`, `lat`, `lon`, `kind` |

## Relationships

| type | count | meaning |
|---|---:|---|
| `TRANSMITTED` | 245,931 | one hop of one route read from the Arabic isnad, teacher → student (or → compiler), with `hadith`, `route`, `pos`, `via` (text, convergence, inherited, corrected, attested, generation …), `reconstructed`, `inherited`, `partial`, and `kind` (`muallaq` on a compiler's citation without a chain) |
| `THROUGH` | 198,568 | report → narrator, with the indices of the report's routes the narrator sits on and `on_all_routes` |
| `TAUGHT` | 26,712 | every stated hop aggregated per pair: `versions`, `collections`, `evidence` (attested / recurrent / recorded), `chronology` (on date intervals, stated hops only), `gap_years`, `reconstructed_only`, `stated_versions` |
| `ROOT` | 44,927 | report → the first transmitter of each route (`route` id, `partial` when the text stops short of the origin); a report can have several Companions as roots |
| `CORROBORATES` | 5,901 | narrator → report: named by the compiler after the chain ("Salih and Yunus also related it"), never a hop |
| `REFERS_TO` | 2,343 | report → report: a "with this isnad" record with no wording of its own, pointing at the one it repeats |
| `VERSION_OF` | 16,043 | report → its family of parallel versions |
| `PARALLEL` | 14,353 | report → report with matn overlap: `containment`, `jaccard`, `shared`, `cross_collection` |
| `IN_COLLECTION` | 34,457 | report → collection |
| `GRADED` | 10,061 + 18,340 + 33,266 | narrator → critic, with the critic's words (`raw`), the mapped `rank`, and `mixed` / `contested` / `disputed_companion`; and report → scholar, with the grade as printed (`grade`: "Sahih", "Da'if in chain", …), a colour `class`, `source` and `url` (sunnah.com for al-Albani on Abu Dawud and for Darussalam; islamicurdubooks.com, in Arabic with `lang: ar` and Za'i's reasons as `detail`, for al-Albani on the other three Sunan and for Zubair Ali Za'i) |
| `LIVED_IN` / `DIED_IN` / `TRAVELLED_TO` | 8,660 / 1,251 / 804 | recorded places |
| `COMPILED` | 6 | compiler → collection |

## Why these shapes

* **`TRANSMITTED` keeps the report and the route on the edge** (`hadith`,
  `route`). Every route carries its complete set of hops, shared trunk
  included, and starts at its own `ROOT {route}`, so a quantified path
  pattern walks exactly one recorded route and can never splice two:
  `(root) (()-[r:TRANSMITTED WHERE r.hadith = $id AND r.route = k]->())+ (:Compiler)`.
  A test checks that all 44,927 route ids walk exactly one path.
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
