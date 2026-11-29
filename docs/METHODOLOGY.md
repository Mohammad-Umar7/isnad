# Methodology

How the graph is built, what each derived fact means, and what it does not
mean. Every number below comes from `python pipeline/run_all.py` and is
pinned by the tests in `tests/`.

## 1. Reports and chains

SemanticHadith KG v2 gives 34,457 reports from the six canonical
collections (al-Bukhari 7,562 · Muslim 7,563 · Abu Dawud 5,274 ·
al-Tirmidhi 3,956 · al-Nasa'i 5,761 · Ibn Majah 4,341), each with a chain of
narrator ids. `pipeline/ttl_reader.py` reads the 211 MB Turtle file in about
15 seconds; `pipeline/parse_semantic_hadith.py` walks every chain from its
root segment (the transmitter closest to the source) to the compiler's
teacher, giving 204,792 chain positions. 446 reports carry no chain.

## 2. Repairing flattened chains (tahwil)

Compilers often give several routes in one isnad, joined by the tahwil mark
(ح): "Abu Bakr told us, from Yazid; *ha*, and Ibn Rumh told us, from
al-Layth; both from Yahya ibn Sa'id …". The source stores such an isnad as a
single sequence, which would invent hops (al-Layth → Yazid).

`pipeline/routes.py` splits a chain where the generation steps *backwards*
(on any step back when the text carries the tahwil mark, on steps of two or
more generations otherwise) and re-attaches each new route to the trunk:

1. if the route opens by naming someone already on the chain, the routes
   converge on that narrator (Sahih Muslim 2905a, Shamela 7292: "Qutayba from al-Layth; *ha*; Ibn
   Rumh from al-Layth, from Nafi'");
2. else to a trunk narrator the biographical dictionaries list as a teacher
   of the route's first transmitter, preferring the one that makes parallel
   routes alike in length (Ibn Majah 4227);
3. else to the deepest trunk narrator of an earlier generation.

Result: 30,161 chains are linear; 3,850 were re-split into 8,927 routes.

Two more repairs make every route a simple path. The source sometimes
prepends narrators the compiler mentions *after* the text as corroboration
(al-Bukhari 7: "Salih, Yunus and Ma'mar followed him from al-Zuhri"), so a
narrator appears twice in one route; the route continues after that
narrator's first appearance (735 loops cut). A route that starts mid-chain
inherits the longer route's prefix up to its first narrator when that keeps
it simple (370 routes). Reports transmitted from more than one Companion
keep each route's own root.

**Route identity.** Every route is stored complete, shared trunk included,
under its own id, and starts at its own `ROOT {route}` edge. Queries follow
one id, so a path can never splice two branches. All 39,088 routes walk
exactly one path from their root to the compiler
(`tests/test_route_identity.py`). Repaired hops are marked
`reconstructed: true`; the worked cases are unit tests
(`tests/test_routes.py`).

## 3. Linking narrators across sources

The two sources describe the same people with no shared id, and every grade
ISNAD shows depends on this link, so it is done conservatively and recorded
with its evidence (`data/derived/narrator_links.jsonl`, and `link_confidence`
on every narrator).

* **Pass 1 (attributes).** Candidates share the opening of the name (ism,
  ibn, father; compound names such as "Abd Allah" kept whole). Each is
  scored on the shared lineage prefix of the full names, overlap with the
  candidate's name variants, death year (equal: strong; > 15 years apart:
  ruled out), generation against Ibn Hajar's tabaqa, kunya, nisbas and
  places in common.
* **Pass 2 (the graph).** If X heard from Y in the chains, X's true
  dictionary entry should list Y's among its teachers or students. Every
  candidate gains a vote for each chain neighbour whose confident pass-1
  link agrees with its dictionary lists. The transmission network itself
  separates namesakes that attributes cannot.
* **Acceptance.** A link needs a clear score and a clear margin over the
  runner-up; otherwise the narrator stays unlinked and shows no grade.

Result: 5,658 of 6,786 narrators linked (3,558 high, 2,100 medium
confidence), covering **93.4% of all chain positions**. 5,500 links are
supported by the graph vote.

## 4. Grades

Grades are shown as the critic wrote them, with the critic and the work:
Ibn Hajar (*Taqrib al-Tahdhib*) and al-Dhahabi (*al-Kashif*). For ordering
and colour they are mapped onto **Ibn Hajar's own twelve ranks** from the
introduction to the *Taqrib* (1 Companion … 3 *thiqa* … 4 *saduq* … 6
*maqbul* … 8 *da'if* … 12 *kadhdhab*); 99.3% of Ibn Hajar's phrases map
(`pipeline/grades.py`, `tests/test_grades.py`). Unmapped phrases keep their
text and no rank. The *weakest link* on a route is a signal, never a
verdict: classical criticism also weighs continuity, corroboration and
hidden defects, and ISNAD does not grade reports.

## 5. Evidence for each hop

Every teacher → student pair is aggregated into one `TAUGHT` relationship
with an evidence level:

| level | meaning | links |
|---|---|---|
| `attested` | the biographical dictionaries list the student among the teacher's students, or the teacher among the student's teachers | 21,866 |
| `recurrent` | not in the dictionaries, but recorded in chains of two or more collections | 1,862 |
| `recorded` | in the indexed chains only | 6,236 |

"Recurrent" is deliberately not called corroboration: two compilers may
inherit the same chain.

## 6. Chronology

For each pair, the recorded years (AH) are checked:

| status | rule | links |
|---|---|---|
| `impossible` | the student was born after the teacher died | 190 |
| `implausible` | the student died over a century after the teacher | 81 |
| `tight` | 80 to 100 years between their deaths | 153 |
| `ok` | otherwise | 22,693 |
| `unknown` | a year is missing | 6,847 |

Lifetime overlap shows only that a meeting was possible, never that it
happened. An impossible link points at a gap in the chain (*inqita'*), a
dating error in the sources, or a mis-identified narrator. Example: the
chains record Qatada (born ~60 AH) hearing from Abu Hurayra (died 57 AH);
classical critics likewise treat Qatada's reports from Abu Hurayra as broken,
and al-Tirmidhi's own text of report 2069 says so: Qatada says "*I was told*
that Abu Hurayra said", naming no source.

## 7. Report families

SemanticHadith links similar reports only inside one collection.
`pipeline/families.py` compares the matn (the transmitted words) of every
report with every other report sharing rare three-word shingles (an inverted
index keeps this to seconds). Two reports are parallel when they share at
least 55% of the shorter matn's shingles and at least 6 shingles. Families
are connected components of parallel links plus each collection's own
"strongly similar" links; components larger than 60 are split back to their
strongest links, since a giant component means a shared formula, not one
report.

Result: 23,355 parallel links; 3,653 families covering 14,995 reports, 2,736
of them spanning two or more collections. Sahih al-Bukhari 1 forms a family
of 14 versions across all six books.

## 8. Breadth, pivots and surgery

* **Breadth** counts distinct narrators per generation over every route of
  every version. Only generations that every version passes through can be a
  stage of the report's transmission. Where one narrator carries every
  version, classical terminology calls the report *gharib* at that stage;
  where never fewer than two do, *'aziz*. ISNAD never labels a report
  *mutawatir*: that is a scholarly judgement, not a count.
* **Pivots** are narrators on every version (the *madar*). Describing a pivot
  is structural; it is not the historical "common link" theory.
* **Surgery** removes one narrator and asks which versions keep a complete
  route from first transmitter to compiler. It shows which evidence depends
  on whom, not whether anything is authentic.
* **THROUGH** stores, per report, which of its routes each narrator sits on,
  so "which reports rest on this narrator alone?" is one hop of traversal.
  Tests check it agrees with the path-based surgery query.

## 9. The verification gate

`isnad/verify.py` (and its browser port `web/js/gate.js`):

1. detect the language (Arabic or English);
2. fold the text (Arabic: no diacritics, unified letter forms);
3. fetch candidates with Relate's fulltext `SEARCH`;
4. align each candidate word by word (longest common subsequence);
5. decide:
   * **VERIFIED** when the wording occurs in a stored report and its chain
     resolves in the graph;
   * **ALTERED** when a stored report matches closely (60%+ of the words,
     a run of 5+ words verbatim, 80%+ precision in the matched window) but
     words were added, dropped or changed. The diff shows them;
   * **NOT_FOUND** otherwise. A loose match (a paraphrase or another
     translation) is NOT_FOUND with the closest report attached, and no
     diff: a translator's wording is not an alteration.

NOT_FOUND never means "fabricated": six collections are not every book.
The gate always returns the stored text verbatim; callers must render that
field, never their own rewording. No model is involved anywhere in the gate.

## 10. Known limits

* Narrator links are probabilistic; unlinked narrators (7%) show no grade.
* Route repair is heuristic where the dictionaries are silent.
* Co-narrators at the same level ("Zuhayr ibn Harb *and* Abu Ghassan told us")
  are sometimes stored by the source as consecutive chain positions. ISNAD
  does not split these yet, so a few hops join two peers rather than a
  teacher and a student; they show as `recorded` (never `attested`), and a
  date check on such a hop can raise a false flag. Sahih Muslim 348a (Shamela 783) is an
  example.
* Families depend on wording overlap; short or formulaic reports may join
  the wrong family or none.
* English text exists mainly for Sahih al-Bukhari; English checks of other
  collections are limited (Arabic works for all six).
* The corpus is six collections. Nothing ISNAD reports is a religious ruling.
