# Accuracy audit, 29 November 2026

Hadith are sacred texts, and a tool that claims to check quotations has to
be held to a higher standard than the chatbots it checks. So before
submission the whole corpus was audited: every reference number, every text,
a hand-read sample of chains, the narrator grades and dates, the report
families, and the wording of every claim the site makes. This page records
what was wrong, what was fixed, and what is still imperfect.

The audit was done by the project's AI assistant (Claude), working with
three AI sub-agents that each read the Arabic of their sample by hand. It is
not a review by a scholar of hadith. Every check below is reproducible from
the repository, and corrections are welcome as issues.

## 1. Reference numbers and texts: all 34,457 reports

**What was wrong.** The source takes its texts from islamicurdubooks.com in
the *Shamela* numbering. For al-Bukhari, Abu Dawud, al-Tirmidhi and Ibn
Majah that is the standard numbering. For Sahih Muslim and Sunan an-Nasa'i
it is not: the site showed "Sahih Muslim 7292", a number that does not exist
on sunnah.com (whose Muslim numbers, Abd al-Baqi's, stop at 3033). In a tool
about false citations, that is the one mistake we cannot make.

**What was done.** `pipeline/references.py` matched every report to its
sunnah.com entry by its Arabic text (same words, folded), across all six
books, and records only the reference number and link
(`data/references/sunnah_com.tsv`).

| collection | reports | matched to sunnah.com by text | same number as the source |
|---|---:|---:|---:|
| Sahih al-Bukhari | 7,562 | 7,557 | 7,536 |
| Sahih Muslim | 7,563 | 7,561 | 0 (different numbering) |
| Sunan Abi Dawud | 5,274 | 5,274 | 5,268 |
| Jami at-Tirmidhi | 3,956 | 3,947 | 3,928 |
| Sunan an-Nasa'i | 5,761 | 5,760 | 288 (numbering drifts by up to 32) |
| Sunan Ibn Majah | 4,341 | 4,341 | 4,334 |
| **all** | **34,457** | **34,440 (99.95%)** | |

Every report is now cited by the number readers can look up ("Sahih Muslim
2905a", with "Shamela no. 7292" beside it) and links to sunnah.com. The 17
reports no sunnah.com entry carries (empty or garbled source texts) say
"source no." or "Shamela no." instead of posing as citable.

**English.** The source attaches a short English matn to each Bukhari
report, and for 476 of them (6%) it is the translation of the *neighbouring*
hadith (Bukhari 3 carried Bukhari 4's text). The site now uses only the full
English text, and only where it matches the same hadith's English on
sunnah.com: 12,689 reports. English covers al-Bukhari and Abu Dawud only, and
the site says so wherever English is searched.

**Text defects fixed:** leaked link markup in 4 texts (which also hid a
narrator in each), 326 doubled isnad verbs ("حدثنا حدثنا"), 3 misspelt
HTML entities, 32 stray markers.

## 2. Chains: are the routes the ones the Arabic states?

**What was wrong.** A hand-read sample of 72 reports (12 per book, seed 11)
found **22 wrong** chains (46 correct, 4 minor). Weighted to the corpus,
about one report in five:

* co-narrators ("A **and** B told us") drawn as teacher and student
  (≥ 2,729 reports, 22% of Muslim), e.g. Abu Sa'id drawn as Abu Hurayra's
  teacher in Sunan an-Nasa'i 2440, though both heard the Prophet ﷺ;
* the compiler's closing notes ("Salih, Yunus and Ma'mar also related it
  from al-Zuhri") turned into extra routes to the compiler (1,967 routes),
  e.g. two invented routes in Sahih al-Bukhari 7;
* chains split where the text has no *tahwil* mark (1,767 reports), and a
  loop repair that could drop a route's Companion.

**What was done.** `pipeline/isnad_parse.py` now reads every chain from the
Arabic isnad itself: it aligns the source's narrator tags to the names in the
text and decides each join from the words between them (a transmission verb
is a hop; "and" without one makes co-narrators; ح opens a new route;
"both/all of them from X" merges them; the isnad ends at the Prophet ﷺ, at
"with this isnad", or at the compiler's note). Narrators named after the
chain are stored as `CORROBORATES`, never as hops; a compiler's citation
without a chain (*muʿallaq*) is marked as such; a "with this isnad" record
inherits the upper chain from the record it points back to, marked
`inherited`.

| check | before | after |
|---|---:|---:|
| hand-read sample, seed 11 (72 reports): wrong | 22 | 0 (rules were tuned on it) |
| fresh sample, seed 12 (36 reports): correct / minor / wrong | — | 34 / 1 / 1 |
| routes ending at someone who could not have taught the compiler | 1,967 | 6 (pinned in a test) |
| later narrator placed above a Companion | 401 hops | 0 |
| co-narrator signal (peers joined without a verb) | 2,729 reports | 95 |
| reports flagged by any automatic check | 4,508 | 409 |

The one wrong report in the fresh sample (Sunan Abi Dawud 4436) comes from
the source tagging «محمد» as the wrong man; such source tags are kept as
they are. `tests/test_route_validators.py` runs the corpus validators and
ten gold reports in CI.

Sahih al-Bukhari 1 was right before and is right now: all 18 routes of its
versions match the Arabic. Its family now also holds Muslim's "with this
isnad" record of the same hadith, so it has **15** versions: remove Yahya
ibn Sa'id and **0 of 15** survive, remove Malik ibn Anas and **11 of 15** do.
This matches the classical description of the hadith: carried by one
narrator at each stage from Umar to Yahya ibn Sa'id, then widely.

## 3. Narrators: identities, grades and dates

**Identities.** The famous homonyms (the two Sufyans, the two Hammads, the
two Yahya ibn Sa'ids, Malik ibn Anas and Anas ibn Malik) were all linked
correctly. Eight wrong links were found and are now vetoed (a death-year gap
of more than 15 years against every recorded opinion blocks a link), e.g. a
record that merged the Companion Ayman ibn Umm Ayman with a later Ayman.
Names shared by different people now carry a short disambiguator ("Abdullah
ibn Umar al-Adawi (Companion, d. 73)" / "(al-Umari, d. 171)"); 1,973 English
names rendered letter by letter are marked "approx. spelling".

**Grades** (`pipeline/grades.py`):

| problem | before | after |
|---|---:|---:|
| shown as "Companion" although the critic denies it (Marwan ibn al-Hakam, Umar ibn Abd al-Aziz …) | 25 Ibn Hajar, 11 al-Dhahabi | 0, and 2 scan hits checked: correct |
| Companions with a critic's grade or none (Umar ibn al-Khattab showed "Highest reliability") | 16 | 1 |
| "truthful, but errs / confused late" shown as plain "Truthful" | 140 | 2 (checked: correct) |
| negated praise ("not reliable", "not to be written") shown as praise | 17 | 0 (2 scan hits checked: correct) |
| accused of lying or forgery, shown as "Truthful" or unranked | 15 | 0 (1 scan hit checked: correct) |
| rules firing on names or titles ("Salih Jazara", "Shaykh al-Islam") | 8 | 0 |

Where critics disagree, the site now says "critics disagree" rather than
picking the favourable rank; disputed Companions say so.

**Dates** (`pipeline/parse_ar_sanad.py`). Death years had been read as the
first number in the dictionary's cell, often a minority opinion (al-Thawri
159, Jabir 68, Sa'id ibn al-Musayyib 87). Dates are now intervals over every
recorded opinion, the year shown is the one Ibn Hajar states where he states
one (al-Thawri 161, Ibn Uyayna 198, Jabir 78, Ibn al-Musayyib 94), and the
card shows the spread. Decades ("in the 120s") are no longer shown as exact
years, and births counted from the start of revelation are no longer read as
Hijri years (Aisha: 9 BH, not "4 AH").

## 4. "Impossible" links

The site used to advertise **190** teacher → student links the dates make
impossible. The audit found **161 of them false**: 129 came from the chain
errors above, 27 from date parsing, 5 from wrong identities. A flag is now
raised only when every recorded opinion rules the hearing out, and only for
hops stated in a chain's own text. **23** remain. The best known are the
classical breaks the critics themselves record (Ibrahim al-Nakha'i from Ibn
Mas'ud, Ata' ibn Yasar from Mu'adh); a few come from the source leaving out
a "from his father" link (Aisha → Hisham ibn Urwa, where the text has Urwa).
The site words every flag as a question for the sources, not a verdict.

## 5. Report families

Seven of the ten largest "families" (groups of the same report across the
six books) merged unrelated hadith: one of 60 held eclipse reports from 13
Companions with unrelated sayings, held together by stock phrases; 2,128
records had chain text where their wording should be. `pipeline/families.py`
now never compares chain text, ignores 46 stock formulae, needs near-identical
wording to join reports of different Companions, and clusters without
chaining. Families: 3,653 → **5,218**; largest: 60 → **25**; the ten largest
were each read and are each one report. The cost: some long reports retold
in different words are split across several small families.

## 6. Wording on the site

* The Verify tab asked "May this be quoted as a hadith?". Being in a
  collection is not a grading, so it now asks whether the quotation is in the
  books, and every result says whose words they are (the Prophet ﷺ, a
  Companion, a later figure, as the source marks them) and what inclusion
  means: al-Bukhari and Muslim set out to include only authentic reports; the
  four Sunan hold authentic and weak ones.
* "Not found" never says "fabricated", and English searches say they cover
  only two books.
* Two display bugs were fixed: hop counts doubled after a verification, and a
  verification started before the chains loaded never finished.

## 7. Still imperfect

* Identity errors that come from the source's own narrator tags are kept as
  they are (e.g. Jami at-Tirmidhi 25 names the elder Nasr ibn Ali for the
  younger).
* "I was told" (حُدِّثتُ) and a narrator's "or" are drawn as plain hops;
  some "with this isnad" records stay partial because no earlier record
  names their convergence narrator (245 partial routes in all, each marked).
* Some long reports are split across families rather than merged.
* Grades and dates come from AR-Sanad's extracts of the dictionaries; the
  audit checked them against the classical works from memory, not page by
  page. A specialist's review would still add real value.
* Sahih al-Bukhari 4694 (Tafsir, Surat Yusuf) is missing: the source has an
  empty record for it, with no text and no chain, so the store holds 7,562
  of al-Bukhari's 7,563 numbered reports.

## 8. Second pass, 29 November: grades, generations, the reader's path

**Generations.** The tower and the galaxy numbered generations with the
source's own field. Checked against Ibn Hajar's *Taqrib* for the 5,603
narrators linked to an entry, it differs for 605 (11%), mostly by one: Yahya
ibn Sa'id al-Ansari is "of the fifth" for Ibn Hajar and 6 in the source,
Muhammad ibn Ibrahim al-Taymi "of the fourth" and 5, Abd ibn Humayd "of the
eleventh" and 10; 40 narrators whose companionship is a childhood sighting
or disputed ("lahu ru'ya", "mukhtalaf fi suhbatihi") are of Ibn Hajar's first
and the source's second, and their card says so in Ibn Hajar's words. The store now shows
Ibn Hajar's number wherever he gives one (`generation_source`), and Bukhari 1
reads as the classical works describe it: one narrator at generations 1, 2,
4 and 5. The chain parser and its validators keep the source's numbers
(`generation_sh`), so no route changed.

**Report grades.** A reader asked whether the site says sahih, hasan or
da'if. It now shows, for the four Sunan, the grade sunnah.com prints under
each hadith, always with the scholar's name (al-Albani for Abu Dawud, the
Darussalam edition for the other three; 18,340 grades on 18,339 reports),
and never one of its own. The grade is taken from the entry whose Arabic text
the report matched, not from its number, because sunnah.com repeats 51
numbers in al-Tirmidhi alone (its two "945" entries are Sahih and Da'if).
Under the grade the site quotes the compiler's own remark where the book
has one (4,418 reports). The case that prompted this shows why both are
needed: Abu Dawud 4104 ("Asma, face and hands") is Sahih for al-Albani,
while Abu Dawud himself writes «هذا مرسل، خالد بن دريك لم يدرك عائشة»
("this is mursal: Khalid ibn Duraik did not meet Aisha").

**The reader's path.** The same reader typed a description, "asma bint abu
bakr face and hands", into the Explore box, which takes reference numbers
only, and then into Verify, which checks quotations word for word: neither
led to the hadith. Explore now sends text to Verify, and Verify lists the
reports that share the reader's words, ranked by how many of the topic
words they hold (Abu Dawud 4104 first). The narrator card, legend and report
panel were cut to what a first visit needs, with the rest folded; a
walkthrough at desktop and phone sizes was screenshotted at every step.

**Reference numbers, again.** Checking every citation against its
neighbours' found 23 out of order. Fixed in `pipeline/references.py`: a
short record ("wa haddathana Qutayba 'an Malik nahwahu") or a chain a book
repeats now takes the matching entry nearest its neighbours, not the first
in the book (Jami at-Tirmidhi 226 had been cited as 153, and carried 153's
grade); a stray space in «وَ حَدَّثَنَا» no longer breaks a match; where
sunnah.com prints a mistyped number on an entry (its Ibn Majah 1965 is
labelled "1955") the standard number is cited, with the chapter page that
holds the text (8 reports); Muslim's two-letter sub-numbers (715aa) link to
their own entry (12 links). 14 citations changed, each checked against its
neighbours; the rest of the 23 are texts a book really gives twice.

**Chains, a third reading (seed 13).** A fresh hand-read sample of 60
reports (10 per book) found 58 correct, 1 minor, 1 wrong; a targeted sample
of 30 reports chosen for the risky constructions (tahwil, co-narrators,
"both/all of them", "with this isnad", mu'allaq, closing notes) found 22
correct, 4 minor, 4 wrong, all in three places: a teacher's note inside the
chain («قال أبو بكر: حدثنا أبو معاوية» in Muslim, «قال أبو عبد الله: هو يحيى
بن الأسود» in Ibn Majah) ended it early; a second route opened after a
Companion («عن أنس، وعن يونس عن ثابت عن أنس») was dropped; and narrative
chains («قلت لأبي ذر: لو رأيت رسول الله…») stopped below the Companion. Corpus
checks put such chains at roughly 1.5 to 2.5% of reports, almost all a
narrator or a route missing rather than a false hop.

`pipeline/isnad_parse.py` now reads all three: a note continues the chain
when a teacher already named gives his wording or a gloss names the narrator
just mentioned; a parallel route after a Companion is opened only where the
text or the dictionaries say where it joins (left out otherwise: 33 cases);
a man in a story who goes on to tell is kept as a teacher step, and the
Companion addressed in a question is read as the source. A new guard removed
6 hops the old parser had drawn from a wording variant ("and X said: from
Y"). 188 reports changed; all were read, and a random 20 were checked
against the Arabic: 20 correct, none worse. The seed-11, seed-12 and seed-13
sets and the gold reports only improved, and 30 new tests pin the cases.

| corpus check | before | after |
|---|---:|---:|
| tagged narrator in the isnad on no route | 84 reports | 49 |
| tagged narrator in the isnad drawn only as a corroboration | 332 | 217 |
| isnad ended at a note with chain after it | 95 | 24 |
| route stopping short at "with this isnad"-like wording, unflagged | 25 | 11 |
| narrators dropped as story mentions | 72 | 37 |

What is left: most of the remaining flags are stories framed in the matn
(«اختلف الناس… فسألوا سهل بن سعد»), parallel routes the dictionaries cannot
join (Sahih al-Bukhari 1918, 1919), and three known wrong hops: Tawus drawn as
hearing Ja'far ibn Rabi'a in Sahih al-Bukhari 1444 (two mu'allaq citations
merged), Ahmad hearing Ma'mar directly in Sunan Abi Dawud 27, and al-Sha'bi
under Amr ibn Maymun in Sahih al-Bukhari 6404. 446 reports (1.3%) have
no chain at all because the source tagged none of their narrators.

**Counts in the docs.** README and GRAPH_MODEL still gave the graph size
from before the family rebuild (45,016 nodes); they now give the store's
own count, printed by `build_store.py`: 46,584 nodes, 660,781
relationships (after the hand corrections and the report grades).

## 9. Hand corrections, the evening of 29 November

The parser fixes in section 8 repair patterns. What the corpus checks still
flagged after them is not a pattern: every case differs, and an automatic
rule that guessed would draw links the text does not state. So these were
read by hand, in the Arabic, one report at a time.

**How.** Five reviewing passes (Claude sub-agents, each given the Arabic, the
source's tags, the stored routes and the dictionaries) went through every
report flagged by the date checks and by the corpus checks for missing
narrators, side-lined narrators and story-framed chains, and proposed the
full set of routes each text states. Nothing they proposed went in unread:
every proposal was checked by script (only narrators the source tagged in
that report, or named beyond doubt by the text, listed with the words that
name them; no narrator twice; no later generation above an earlier one
unless the text says so; every hop in the Arabic in that order), and samples
of every batch, weighted to the proposals that remove a stored hop, were
read again against the Arabic before merging. Where the narrator's presence
at a scene is not stated, the link was kept only where the biographical
dictionaries list the Companion as his teacher (the meeting al-Bukhari
required), or for pairs beyond question (Nafi' from Ibn Umar, Ikrima from
Ibn Abbas); one that met neither was left out. A general rule for Abu
Dawud's «المعنى» was tried and rejected: it gave the right meeting point in 4
of 15 reports and the wrong one in 11, so only those 4 were corrected, by
hand.

Every correction is an entry in `data/references/chain_corrections.json`
with the Arabic words it rests on (`why`), and `tests/test_chain_corrections.py`
checks that the store holds exactly those routes. Three kinds:

| kind | reports | what it does |
|---|---:|---|
| routes read by hand | 491 | the full set of routes the text states replaces the parser's (`via = corrected`); 14 "with this isnad" records still take the earlier record's upper chain (`inherit`), and 11 name a narrator the source left untagged, with the words that name him (`added`) |
| retag | 9 | the source tagged a namesake: «عبيد الله بن معاذ، حدثنا أبي» is Mu'adh ibn Mu'adh, not Bishr ibn Khalid; «ابن عون عن القاسم» is the Basran Ibn Awn (d. 151), not his namesake (d. 232) |
| dates | 5 narrators | `data/references/date_corrections.json`: al-Bukhari's «من مات من الخمسين إلى الستين» is 150-160, not the year 50; Hisham ibn Amir's "died 3" is his father's death at Uhud; elsewhere a wrong year becomes unknown, never a guess |

In 57 of the 491 a hop the stored chain drew is gone, because the text does
not state it or places it elsewhere, for example: al-Zuhri "hearing" his own student Yunus
(Sahih al-Bukhari 4283); Abu Dawud "hearing" Shayban, which he denies in
the text («ولم أسمعه منه»); Hafs ibn Ghiyath "hearing" Abu Mu'awiya where
«كل هؤلاء عن الأعمش» says all of them heard al-A'mash (Sahih Muslim
1552e); Ikrima's mursal version carrying an inherited link to Ibn Abbas that
al-Bukhari himself says is not corroborated (Sahih al-Bukhari 5274). The
rest add the narrator or route the text states and the stored chain lacked:
most often the Companion a Successor asked or heard in a scene («سألت أبا
ذر فقال: سمعت رسول الله»), now drawn as the source.

| corpus check | before section 8 | after section 8 | after the hand corrections |
|---|---:|---:|---:|
| route stops at a Successor while the Companion is only in the story | 309 reports | 306 | 24 |
| tagged narrator in the isnad drawn only as a corroboration | 332 | 217 | 72 |
| tagged narrator in the isnad on no route at all | 84 | 49 | 21 (about 10 are the retagged namesakes the check still counts) |
| route stops at "with this isnad"-like wording, unflagged | 25 | 11 | 5 |
| links the dates make impossible / implausible | 23 / 26 | 23 / 26 | 18 / 6 |

The reports still flagged were read and left as they are, each with its
reason in the review notes: a genuine corroboration after the chain, a scene
the narrator could not have seen and names no source for (mursal), the
compiler's own statement that there was no hearing («ولا أعرف لأبي السفر
سماعا من أبي الدرداء»), or a text that does not settle the reading. The 18
links still marked impossible are mostly the breaks the classical critics
record themselves (Ibrahim al-Nakha'i from Ibn Mas'ud; Ibrahim telling a
scene with Abu al-Darda'), which is what the flag is for.

**Still open.** 446 reports (1.3%) have no chain drawn at all because the
source tagged none of their narrators: they are shown without a tower and
never with a wrong one. Two identity errors have no clean fix (Sunan
an-Nasa'i 437, unsure; Sunan Abi Dawud 1163, whose right narrator has no id
in the source). Hand reading by AI reviewers is still not a scholar's
review, and corrections are welcome as issues.
