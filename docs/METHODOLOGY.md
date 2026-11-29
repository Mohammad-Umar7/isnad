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

## 2. Reading each chain from the Arabic isnad

The source stores a report's chain as one flat sequence of narrator tags.
That loses the structure the Arabic states: several routes joined by the
tahwil mark (ح), co-narrators ("Zuhayr ibn Harb **and** Abu Ghassan told
us"), and the narrators the compiler names *after* the text as
corroboration ("Salih, Yunus and Ma'mar also related it from al-Zuhri").
Read flat, those become hops that never happened. An audit of a hand-read
sample found about one chain in five wrong in this way (see
[AUDIT.md](AUDIT.md)), so routes are now read from the text itself.

`pipeline/isnad_parse.py` finds every tagged name in the Arabic (the source
marks them with double spaces) and aligns it to the source's tag (203,605 of
204,792 positions). The words between two names decide how they join:

* a transmission formula (حدثنا، أخبرنا، عن، سمعت، أن ...) makes the next
  name the teacher;
* "and" with no formula makes co-narrators: one route each, sharing the
  teacher above them;
* ح, or a fresh "and X told us", opens another route; routes merge where a
  name repeats or at the name after "both / all of them from" (كلاهما،
  جميعا، كلهم);
* the isnad ends at the Prophet ﷺ, at "with this isnad", at the compiler's
  own note, or where the matn begins. Names after that are stored as
  `CORROBORATES`, never as hops; a compiler's citation without a chain
  (*muʿallaq*, al-Bukhari's «وقال فلان») is marked `kind: muallaq`;
* a "with this isnad" record (بهذا الإسناد) inherits the upper chain from
  the record it points back to, marked `inherited` (1,206 records).

Only where the text gives no joining point does the parser fall back to the
dictionaries' teacher lists or to generation order, and those hops are
marked `reconstructed` (6,209 of 245,931 hops). Where the corpus checks
still flagged a chain after that, it was read by hand and corrected from the
Arabic (`data/references/chain_corrections.json`, 491 reports, marked
`via: corrected`; see AUDIT §9). Result: 44,927 routes, 7,198 reports with
more than one route, 5,059 corroborations, 382 *muʿallaq* routes, 245
routes that stop short of their origin (`partial`).

**Route identity.** Every route is stored complete under its own id and
starts at its own `ROOT {route}` edge, so a query that follows one id walks
exactly one route and can never splice two branches
(`tests/test_route_identity.py`). `tests/test_route_validators.py` checks
every route in CI: no later narrator above an earlier one, a plausible
teacher of the compiler at the end of every route that is not *muʿallaq*,
and ten hand-checked gold reports.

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

A death-year gap of more than 15 years against every opinion the dictionary
records vetoes a link, as does a death year impossible for the narrator's
generation.

Result: 5,668 of 6,786 narrators linked (3,628 high, 2,040 medium
confidence), covering **94.0% of all chain positions**. 5,508 links are
supported by the graph vote. The audit found the famous homonyms all linked
correctly and 8 wrong links, now vetoed.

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

**Report grades.** For the four Sunan the site shows the grade sunnah.com
prints under each hadith, with the scholar's name: al-Albani for Sunan Abi
Dawud, the Darussalam edition for Jami at-Tirmidhi, Sunan an-Nasa'i and Sunan
Ibn Majah (`pipeline/sunnah_grades.py`, `data/references/sunnah_grades.tsv`,
18,340 grades on 18,339 reports). A report takes the grade of the very entry
its Arabic text was matched to, not of its number: sunnah.com repeats some
numbers (51 in al-Tirmidhi, e.g. two entries "945", one Sahih and one
Da'if). The words are kept as printed ("Da'if in chain", "1: Hasan 2:
Da'if"); only spelling variants of one word are unified. Al-Bukhari and
Muslim carry no grade line; the site says what the two books set out to
include instead.

**Al-Albani and Zubair Ali Za'i, all four Sunan.** Every hadith page of the
four Sunan on islamicurdubooks.com, the site our reports and chains come
from, ends with «قال الشيخ الألباني: …» and «قال الشيخ زبير على زئي: …».
`pipeline/urdubooks_grades.py` reads those two lines from the very page each
report was taken from (same book, same number, so no matching is involved),
keeps them verbatim (Za'i's reasons and source too: «إسناده ضعيف … انوار
الصحيفة، صفحه 146»), and drops what is not a grade (placeholders, «سكت عنه
الشيخ»): 38,145 grades. Al-Albani's Abu Dawud grades appear on both sites;
they agree on 4,871 of 4,876 (99.9%), and where they disagree (5 reports,
Abu Dawud 481-498) both are shown, each with its site, and the page says
one site has copied it wrong. The Darussalam edition's
grade is not Za'i's (Ibn Majah 2217: Darussalam Da'if, Za'i Sahih), so the
three graders stay apart, and the site says "scholars differ" where one
calls a report sound and another weak.

**The compiler's own note.** Abu Dawud, al-Tirmidhi, an-Nasa'i and
al-Bukhari often end a report with their own remark ("qala Abu Dawud: hadha
mursal, Khalid ibn Duraik lam yudrik A'isha"; al-Tirmidhi's "hadha hadith
hasan sahih"). It is kept verbatim (4,418 reports, cut at 320 characters)
and shown under the grade, so a later scholar's grade never hides the
compiler's own word on the chain.

**Generations** are Ibn Hajar's twelve *tabaqat* (Taqrib) wherever the
narrator is linked to his entry, and SemanticHadith's number otherwise. The
two disagree for 11% of linked narrators, mostly by one (Yahya ibn Sa'id
al-Ansari: Ibn Hajar "of the fifth", SemanticHadith 6; those whose
companionship is a childhood sighting or disputed are of Ibn Hajar's first). The chain parser still
uses the source's numbers, kept as `generation_sh`.

## 5. Evidence for each hop

Every teacher → student pair is aggregated into one `TAUGHT` relationship
with an evidence level:

| level | meaning | links |
|---|---|---|
| `attested` | the biographical dictionaries list the student among the teacher's students, or the teacher among the student's teachers | 22,129 |
| `recurrent` | not in the dictionaries, but recorded in chains of two or more collections | 1,461 |
| `recorded` | in the indexed chains only | 3,122 |

"Recurrent" is deliberately not called corroboration: two compilers may
inherit the same chain.

## 6. Chronology

For each pair, the recorded years (AH) are checked:

| status | rule | links |
|---|---|---|
| `impossible` | on every recorded opinion, the student was born after the teacher died (hops stated in the text only) | 18 |
| `implausible` | even the most favourable reading puts the student's death over a century after the teacher's (stated hops only) | 6 |
| `tight` | 80 to 100 years apart on the most favourable reading | 103 |
| `ok` | otherwise | 20,361 |
| `unknown` | a year is missing | 6,224 |

Years are intervals over every opinion the dictionary records (decades,
"after 90", births counted from the start of revelation), never the first
number in the entry. Before the audit the site showed 190 `impossible`
links; 161 of them were artefacts of chain errors, date parsing or wrong
identities.

Lifetime overlap shows only that a meeting was possible, never that it
happened. An impossible link points at a gap in the chain (*inqita'*), a
dating error in the sources, or a mis-identified narrator. Example: Sunan
Abi Dawud 5261 has Ibrahim al-Nakha'i (born 38 or 50 AH) narrating from Ibn
Mas'ud (died 32 AH); the critics describe Ibrahim's reports from Ibn Mas'ud
as *mursal*, with the intermediaries unnamed. The rule is deliberately
cautious: Qatada from Abu Hurayra (al-Tirmidhi 2069, where Qatada himself
says "*I was told* that Abu Hurayra said") is not flagged, because Qatada's
dictionary entry lists several teachers who contradict its own birth year,
and a contradicted year is not used to accuse a chain.

## 7. Report families

SemanticHadith links similar reports only inside one collection.
`pipeline/families.py` compares the matn (the transmitted words) of every
report with every other report sharing rare three-word shingles (an inverted
index keeps this to seconds). Two reports are parallel when they share at
least 55% of the shorter matn's shingles and at least 6 shingles. Records
with no wording of their own (a "with this isnad" pointer) are never
compared; they join the family of the record they point back to. 46 stock
formulae ("he praised Allah and extolled Him, then said: to proceed",
"O Allah, I seek refuge in You from") are ignored. Reports whose chains name
different Companions join only with near-identical wording (containment
0.8, Jaccard 0.5). Clustering is average-linkage, and every member must
reach the threshold with the family's medoid or with half its members, so
a chain of loosely similar reports cannot grow into a topic.

Result: 14,353 parallel links; 5,218 families covering 16,043 reports, 3,327
of them spanning two or more collections; the largest has 25 members.
Sahih al-Bukhari 1 forms a family of 15 versions across all six books (the
14 parallel versions and Muslim's "with this isnad" record).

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

* Narrator links are probabilistic; unlinked narrators (6%) show no grade,
  and medium-confidence links say so on the narrator card.
* The source's own narrator tags are kept: where it names the wrong man
  (Jami at-Tirmidhi 25: the elder Nasr ibn Ali for the younger), so does
  ISNAD. A fresh hand-read sample of 36 chains found 1 such error.
* "I was told" (حُدِّثتُ) and a narrator's doubt ("or") are drawn as plain
  hops; 217 "with this isnad" records stay partial.
* Families depend on wording: long reports retold in different words are
  split across several small families rather than merged.
* English text exists for Sahih al-Bukhari and Sunan Abi Dawud only; English
  checks of the other four books are not possible (Arabic works for all six).
* The corpus is six collections. Nothing ISNAD reports is a religious ruling.
