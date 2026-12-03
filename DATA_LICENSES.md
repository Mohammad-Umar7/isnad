# Data sources and licences

ISNAD's code is MIT licensed (see `LICENSE`). The graph in `data/isnad/` and
the exports in `web/data/` are built from the public datasets below. Their
own licences and citation requests apply to the data they contribute.

## SemanticHadith KG v2

* What ISNAD uses: 34,457 reports from the six canonical collections (Arabic
  text, English text where present, chapter titles, collection references),
  their narrator chains, the collections' own similarity links, and 6,786
  narrator records (names, generation, death year, residence).
* Source: <https://github.com/A-Kamran/SemanticHadith-V2>
* Licence: the repository is published under CC0 1.0; the ontology header
  declares CC BY-SA 4.0. ISNAD credits the work under both readings.
* Credit: Amna binte Kamran (creator) and Bushra Abro (contributor), as
  recorded in the ontology header. Please cite the work as its repository
  asks.

## AR-Sanad narrator data

* What ISNAD uses: 18,298 narrator entries with Ibn Hajar's grade
  (*Taqrib al-Tahdhib*), al-Dhahabi's grade (*al-Kashif*), generation
  (*tabaqa*), birth and death years, cities lived in, died in and travelled
  to, and the teacher and student lists of each narrator.
* Source: <https://github.com/somaia02/Narrator-Disambiguation>
* Licence: no licence file is published. The grades and biographical facts
  are those of classical works in the public domain (Ibn Hajar d. 852 AH,
  al-Dhahabi d. 748 AH); ISNAD redistributes derived facts with attribution
  for research and education. Rights holders may open an issue to have data
  removed.
* Credit: the Narrator-Disambiguation project (AR-Sanad). Please cite the
  work as its repository asks.

## Citations and report grades

* **sunnah.com**: each report is matched by its Arabic text to its
  sunnah.com entry, for the citable number and link
  (`data/references/`), and for the four Sunan the grade line sunnah.com
  prints under the entry is kept with the scholar's name (al-Albani for
  Sunan Abi Dawud, the Darussalam edition for the other three; 18,340
  grades).
* **islamicurdubooks.com**, the site SemanticHadith's texts come from: for
  the four Sunan, the lines «قال الشيخ الألباني» and «قال الشيخ زبير على
  زئي» under each report (38,145 grades, Zubair Ali Za'i's reasons
  included); for al-Bukhari and Muslim, the ruling the site prints under
  every report of the two books.
* Licence: neither site states an open licence. ISNAD stores only these
  short grade lines, verbatim, each with the scholar's name and a link to
  the page it comes from, for research and education. Rights holders may
  open an issue to have data removed.

## What ISNAD adds

The narrator links between the two sources, the repaired transmission
routes, the report families, the evidence levels, the chronology checks and
the English transliterations are ISNAD's own derived work, MIT licensed with
the code, and documented in `docs/METHODOLOGY.md`.

## Translations

English texts are the translations carried by SemanticHadith (mostly the
widely circulated Muhsin Khan translation of Sahih al-Bukhari). They are
included for reading and search, not as an authoritative translation.

## Software

* Relate 1.4.0 (Apache-2.0): the `relate-db` Python package and the
  `@relate/relate-wasm` WebAssembly build vendored in `web/vendor/relate/`
  (licence and notices in its `README.md` and `package.json`).
* three.js (MIT), loaded from jsDelivr by the explorer.
* Fonts: Inter, Amiri, JetBrains Mono (SIL Open Font License), from Google Fonts.
