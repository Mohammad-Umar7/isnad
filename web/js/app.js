// ISNAD explorer: wires the Relate worker, the data, the two 3D views and
// the panels together.

import { boot, onWorkerEvent, query, queryText, cypher, queryLog, QUERY_NAMES, DATA_BASE } from "./db.js";
import { G, loadData, findReport, findNarrators, REGIONS, SECTORS, rankColor, COLLECTIONS } from "./data.js";
import { buildGalaxy, onGalaxy, showGalaxy, select as selectStar, clearSelection } from "./galaxy.js";
import { openFamily, onTower, remove, restore, showTower, currentTower } from "./tower.js";
import { verify } from "./gate.js";
import { controls, frame } from "./scene.js";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]).replace(/ﷺ/g, "<span class='saw'>ﷺ</span>");
let mode = "galaxy";
let relateReady = false;
let gateReady = false;
let towerReadyResolve, linksReadyResolve;
const towerReady = new Promise((r) => (towerReadyResolve = r));
const linksReady = new Promise((r) => (linksReadyResolve = r));

// ------------------------------------------------------------ loading
onWorkerEvent((m) => {
  if (m.type === "progress") {
    $("#load-bar").style.width = m.pct + "%";
    $("#load-text").textContent = m.detail + "…";
    $("#status-text").textContent = `Relate (WASM): ${m.detail.toLowerCase()}…`;
  }
  if (m.type === "stage" && m.name === "gate") {
    gateReady = true;
    $("#verify-btn").disabled = false;
    $("#verify-btn").textContent = "Verify against the graph";
    if (pendingVerify) runVerify();
  }
  if (m.type === "stage" && m.name === "tower") {
    relateReady = true;
    towerReadyResolve();
    if (location.hash) route(location.hash.slice(1));
  }
  if (m.type === "ready") {
    linksReadyResolve();
    $("#status").classList.add("ready");
    $("#status-text").textContent =
      `Relate 1.4.0 (WebAssembly) · ${m.nodes.toLocaleString()} nodes · ${m.rels.toLocaleString()} relationships · loaded in ${(m.ms / 1000).toFixed(1)}s, in this tab`;
    $("#loader").classList.add("done");
  }
  if (m.type === "query") {
    const e = m.entry;
    $("#last-query").textContent = `${e.label} · ${e.rows} rows · ${e.ms.toFixed(1)} ms in Relate`;
    renderLog();
  }
});

async function start() {
  boot().catch((e) => {
    $("#load-text").textContent = "Relate failed to start: " + e.message;
  });
  await loadData();
  buildGalaxy();
  legend("galaxy");
  samples();
  featured();
  cypherTab();
  // the galaxy is drawn from plain JSON: show it now and let Relate keep
  // loading in its worker, reported in the status bar
  setTimeout(() => $("#loader").classList.add("done"), 400);
}

// ------------------------------------------------------------- modes
// the galaxy drifts slowly; the tower holds still so its names can be read
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const drift = (m) => (controls.autoRotate = m === "galaxy" && !reduceMotion);
drift("galaxy");

function setMode(m) {
  mode = m;
  document.querySelectorAll(".modes button").forEach((b) => {
    b.classList.toggle("on", b.dataset.mode === m);
    b.setAttribute("aria-pressed", b.dataset.mode === m);
  });
  showGalaxy(m === "galaxy");
  showTower(m === "tower");
  drift(m);
  $("#hud").classList.add("hidden");
  legend(m);
  if (m === "tower" && !currentTower()) traceReport(findReport("bukhari 1"));
}
document.querySelectorAll(".modes button").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));

document.querySelectorAll(".tabs button").forEach((b) => {
  b.id = "tabbtn-" + b.dataset.tab;
  b.setAttribute("aria-controls", "tab-" + b.dataset.tab);
  b.setAttribute("aria-selected", b.classList.contains("on"));
  b.addEventListener("click", () => {
    document.querySelectorAll(".tabs button").forEach((x) => {
      x.classList.toggle("on", x === b);
      x.setAttribute("aria-selected", x === b);
    });
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("on", t.id === "tab-" + b.dataset.tab));
    // the card and a removal belong to Explore: leaving it puts the chain back
    if (b.dataset.tab !== "explore") {
      $("#card").classList.add("hidden");
      if (!$("#hud").classList.contains("hidden")) { restore(); $("#hud").classList.add("hidden"); }
    }
  });
});
document.querySelectorAll(".tab").forEach((t) => {
  t.setAttribute("role", "tabpanel");
  t.setAttribute("aria-labelledby", "tabbtn-" + t.id.slice(4));
});
const openTab = (name) => document.querySelector(`.tabs button[data-tab="${name}"]`).click();

// The legend is a small glass card that starts folded, so the first view is
// the picture itself; one click opens it.
let legendOpen = false;
function legend(m) {
  const el = $("#legend");
  el.classList.toggle("collapsed", !legendOpen);
  const body = legendBody(m);
  el.innerHTML = `<button class="legend-toggle" aria-expanded="${legendOpen}" aria-controls="legend-body">
      <span>Legend</span><i aria-hidden="true">${legendOpen ? "−" : "+"}</i></button>
    <div class="legend-body" id="legend-body">${body}</div>`;
  el.querySelector(".legend-toggle").onclick = () => { legendOpen = !legendOpen; legend(mode); };
  frame();
}
// Generations are Ibn Hajar's twelve (tabaqat, in Taqrib al-Tahdhib).
const GEN_NOTE = `<div class="gen-note"><b>Gen</b> = generation, as Ibn Hajar numbers them: <b>1</b> Companions · <b>2–6</b> Successors · <b>7–9</b> their students · <b>10–12</b> the compilers' teachers.</div>`;
function legendBody(m) {
  if (m === "galaxy") {
    return `<div class="title">Colour: where they lived</div>` +
      SECTORS.concat(["unknown"]).map((k) => `<div class="item"><i style="color:${REGIONS[k].color};background:${REGIONS[k].color}"></i>${REGIONS[k].name}</div>`).join("") +
      `<div class="title">Reading it</div><div class="item">centre: Companions; outer rings: later generations</div><div class="item">bigger star: more reports pass through them</div>`;
  }
  return GEN_NOTE + `<div class="title">Lines: why we believe each link</div>` +
      [["#e3bd62", "confirmed by the biographical dictionaries"], ["#e7a33d", "found in two or more books"], ["#7c8698", "only in the chains"], ["#ff4d5a", "dates make it impossible"], ["#8fa3c7", "reconstructed (faint)"], ["#9a8fd0", "no chain given (muʿallaq)"]]
        .map(([c, t]) => `<div class="item"><i class="line" style="color:${c};background:${c}"></i>${t}</div>`).join("") +
      `<div class="title">Dots: Ibn Hajar's grade</div>` +
      [[1, "Companion"], [3, "reliable"], [4, "truthful"], [8, "weak"]]
        .map(([r, t]) => `<div class="item"><i style="color:${rankColor(r)};background:${rankColor(r)}"></i>${t}</div>`).join("") +
      `<div class="item"><i class="ring-dot"></i>gold ring: every version passes through</div>`;
}

// ------------------------------------------------------------- verify
const SAMPLE_EN = "The reward of deeds depends upon the intentions and every person will get the reward according to what he has intended.";
function samples() {
  // The two "words added" texts and the made-up one are test inputs written
  // for this demo, labelled as such: the gate must flag them.
  const list = [
    ["Real hadith (English)", SAMPLE_EN],
    ["Real hadith (Arabic)", "إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ، وَإِنَّمَا لِكُلِّ امْرِئٍ مَا نَوَى"],
    ["Test: words added (English)", "The reward of deeds depends upon the intentions, and every person who fasts on Monday will get double the reward according to what he has intended."],
    ["Test: words added (Arabic)", "إنما الأعمال بالنيات وإنما لكل امرئ ما نوى وأحب الأعمال إلى الله الصيام"],
    ["Test: made-up text", "Whoever shares this message with ten people will receive good news before the week is over."],
  ];
  $("#samples").innerHTML = list.map(([t], i) => `<button class="chip" data-i="${i}">${t}</button>`).join("");
  $("#samples").addEventListener("click", (e) => {
    const i = e.target.dataset.i;
    if (i == null) return;
    $("#quote").value = list[i][1];
    $("#quote").dir = /[؀-ۿ]/.test(list[i][1]) ? "rtl" : "ltr";
    runVerify();
  });
  $("#verify-btn").addEventListener("click", runVerify);
  $("#quote").addEventListener("input", (e) => (e.target.dir = /[؀-ۿ]/.test(e.target.value) ? "rtl" : "ltr"));
}

let pendingVerify = false;
async function runVerify() {
  const text = $("#quote").value;
  if (!text.trim()) return;
  if (!gateReady) {
    pendingVerify = true;
    $("#verdict").innerHTML = `<div class="note">Relate is still indexing the Arabic texts in this tab; your check will run in a moment…</div>`;
    return;
  }
  pendingVerify = false;
  $("#verdict").innerHTML = `<div class="note">Searching 34,457 reports in Relate…</div>`;
  const [r] = await Promise.all([verify(text), gradeNotesReady]);
  const cls = { VERIFIED: "ok", ALTERED: "alt", NOT_FOUND: "no" }[r.verdict];
  const title = { VERIFIED: "Found word for word", ALTERED: "Found, but the wording was changed", NOT_FOUND: "Not found in the six books" }[r.verdict];
  // a near miss is shown in the list of related reports below, not as a source
  const m = r.match;
  const ar = r.language === "ar";
  let html = `<div class="verdict ${cls}"><div class="head"><span class="badge">${r.verdict.replace("_", " ")}</span><span class="title">${title}</span></div>
    <div class="reason">${esc(r.reason)}</div>`;
  if (r.diff && r.diff.length) {
    html += `<div class="diff ${ar ? "ar" : ""}">` + r.diff.map((d) =>
      d.op === "same" ? esc(d.quote) :
      d.op === "added" ? `<span class="add">${esc(d.quote)}</span>` :
      d.op === "dropped" ? `<span class="drop">${esc(d.source)}</span>` :
      `<span class="drop">${esc(d.source)}</span> <span class="chg">${esc(d.quote)}</span>`).join(" ") +
      `</div><div class="diff-legend"><span class="add">red</span> words the quotation adds · <span class="drop">struck</span> words of the report it leaves out</div>`;
  }
  if (m) {
    const rep = G.reportById.get(m.id);
    const speaker = SPEAKER[rep?.type || "none"];
    const head = rep && (rep.type === "marfu" || rep.type === "qudsi" || rep.type === "mixed") ? ["the Prophet ﷺ"] : [];
    html += `<div class="src">
      <div class="label">${esc(m.label)}</div>
      <div class="ref">${rep?.url ? `<a href="${esc(rep.url)}" target="_blank" rel="noopener">Open on sunnah.com ↗</a>` : ""}${rep?.shamela ? `<span>Shamela no. ${esc(rep.shamela)}</span>` : ""}<a href="${esc(rep?.source || "#")}" target="_blank" rel="noopener">Source page ↗</a></div>
      <div class="facts">
        <div class="fact"><span class="k">Whose words</span><span class="v">${esc(speaker)}</span></div>

        <div class="fact"><span class="k">Versions</span><span class="v">${m.versions} across ${(m.collections || []).map((c) => COLLECTIONS[c] || c).join(", ")}</span></div>
      </div>
      ${gradingHtml(rep)}
      ${m.chain && m.chain.length ? `<div class="chainline"><span class="k">Chain, walked in Relate${m.routes > 1 ? ` (first of ${m.routes} routes)` : ""}</span>
        <div class="links">${head.concat(m.chain).map((n, i) => `<span class="${i < head.length ? "prophet" : ""}">${esc(n)}</span>`).join('<i aria-hidden="true">→</i>')}</div></div>` : ""}
      <div class="stored ${ar ? "ar" : ""}" ${ar ? 'dir="rtl" lang="ar"' : ""}>${esc(m.stored_text)}</div></div>
      <div class="actions"><button data-trace="${esc(m.id)}">Trace its transmission in 3D →</button></div>`;
  }
  if (r.verdict === "NOT_FOUND" && r.related?.length) {
    // short inputs are usually a topic search: show the list open
    const short = text.trim().split(/\s+/).length <= 10;
    html += `<details class="related" ${short ? "open" : ""}><summary>Searching by topic? These reports share your words</summary>
      <div class="note">Not the same wording, so nothing above is verified. Open one to read it.</div>` +
      r.related.map((x) => {
        const rep = G.reportById.get(x.id);
        const snip = x.text.length > 170 ? x.text.slice(0, 170).replace(/\s+\S*$/, "") + "…" : x.text;
        return `<button class="rel" data-trace="${esc(x.id)}"><span class="rel-head"><span class="rel-label">${esc(x.label)}</span>${rep?.grades?.length ? [...rep.grades].sort((a, b) => GRADER_ORDER.indexOf(a.by) - GRADER_ORDER.indexOf(b.by)).map((g) => `<span class="hg ${esc(g.class)}">${esc(GRADER[g.by] || g.by)}: ${ARABIC.test(g.grade) ? `<span class="ar" lang="ar">${esc(g.grade)}</span>` : esc(g.grade)}</span>`).join("") : ""}</span>
          <span class="rel-text ${r.language === "ar" ? "ar" : ""}" ${r.language === "ar" ? 'dir="rtl" lang="ar"' : ""}>${esc(snip)}</span></button>`;
      }).join("") + `</details>`;
  }
  html += `</div>`;
  $("#verdict").innerHTML = html;
  $("#verdict .verdict")?.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "nearest" });
  $("#verdict").querySelectorAll("[data-trace]").forEach((btn) =>
    btn.addEventListener("click", () => traceReport(G.reportById.get(btn.dataset.trace))));
}

// Whose words a report records, as the source marks it (SemanticHadith's
// hadith type). Never inferred: unmarked reports say so.
const SPEAKER = {
  marfu: "Attributed to the Prophet ﷺ (marfuʿ)",
  qudsi: "Hadith qudsi: the Prophet ﷺ relating from Allah",
  mixed: "Words of the Prophet ﷺ together with a Companion's (marfuʿ and mawquf)",
  mawquf: "Words of a Companion (mawquf), not attributed to the Prophet ﷺ",
  maqtu: "Words of a later figure (maqtuʿ), not attributed to the Prophet ﷺ",
  none: "Not marked in the source data",
};
// Being in a collection is not a grading. ISNAD grades nothing itself: for
// the four Sunan it shows the grade sunnah.com prints, with the scholar's
// name on it; otherwise it says what the collection is.
const GRADING = {
  SB: "Al-Bukhari set out to include only authentic (sahih) reports.",
  SM: "Muslim set out to include only authentic (sahih) reports.",
  SD: "No grade printed on sunnah.com. Sunan Abi Dawud holds authentic and weak reports.",
  JT: "No grade printed on sunnah.com. Jami at-Tirmidhi holds authentic and weak reports.",
  SN: "No grade printed on sunnah.com. Sunan an-Nasa'i holds authentic and weak reports.",
  IM: "No grade printed on sunnah.com. Sunan Ibn Majah holds authentic and weak reports.",
};
// Al-Bukhari and Muslim carry no grade per report: the scholars accepted
// both books as authentic. islamicurdubooks.com, the source of our texts,
// prints this ruling under every report of the two books (checked on pages
// across both); it is shown verbatim, as the site's, never as ISNAD's.
const BOOK_RULING = {
  SB: { book: "Sahih al-Bukhari", ruling: "الحكم على الحديث: أحاديث صحيح البخاريّ كلّها صحيحة" },
  SM: { book: "Sahih Muslim", ruling: "الحكم على الحديث: أحاديث صحيح مسلم كلها صحيحة" },
};
const GRADER = { albani: "al-Albani", zubair_ali_zai: "Zubair Ali Za'i", darussalam: "Darussalam" };
const GRADER_ORDER = ["albani", "zubair_ali_zai", "darussalam"];
const GRADER_NOTE = {
  albani: "al-Albani's grading of the Sunan, as shown on sunnah.com (Abu Dawud) or islamicurdubooks.com",
  zubair_ali_zai: "Hafiz Zubair Ali Za'i's grading, as shown on islamicurdubooks.com, the source of this report's text",
  darussalam: "the grading printed in Darussalam's English edition, as shown on sunnah.com",
};
// a plain-English gloss only where the grade is one standard term
const GLOSS = {
  "Sahih": "authentic", "Hasan": "good", "Da'if": "weak", "Da'if Jiddan": "very weak", "Maudu'": "fabricated", "Mawdu'": "fabricated",
  "صحيح": "authentic", "حسن": "good", "ضعيف": "weak", "ضعيف جدا": "very weak", "موضوع": "fabricated",
  "حسن صحيح": "hasan sahih", "صحيح لغيره": "authentic through others", "حسن لغيره": "good through others",
  "إسناده صحيح": "its chain is sound", "إسناده حسن": "its chain is good", "إسناده ضعيف": "its chain is weak",
  "إسناده ضعيف جدا": "its chain is very weak", "إسناده موضوع": "its chain is fabricated",
  "منكر": "rejected (munkar)", "شاذ": "anomalous (shadh)",
  "بخاري ومسلم": "in al-Bukhari and Muslim", "متفق عليه": "in al-Bukhari and Muslim", "صحيح مسلم": "in Sahih Muslim",
  "صحيح بخاري": "in Sahih al-Bukhari", "صحيح البخاري": "in Sahih al-Bukhari",
};
const ARABIC = /[؀-ۿ]/;
// a grader's own reasons (Zubair Ali Za'i's), fetched once, shown under his grade
let gradeNotes = null;
const gradeNotesReady = fetch(`${DATA_BASE}/grade_notes.json`).then((r) => r.json()).then((j) => (gradeNotes = j)).catch(() => (gradeNotes = {}));
// the compiler's own remark after the report, verbatim from the book
const COMPILER = { SD: "Abu Dawud", JT: "al-Tirmidhi", SN: "al-Nasa'i", SB: "al-Bukhari" };
const COMPILER_NAME = { SB: "al-Bukhari", SM: "Muslim", SD: "Abu Dawud", JT: "al-Tirmidhi", SN: "al-Nasa'i", IM: "Ibn Majah" };
function noteHtml(rep) {
  if (!rep?.note) return "";
  const mursal = /مرسل/.test(rep.note.replace(/[ً-ْٰ]/g, ""));
  return `<div class="cnote"><span class="who">${COMPILER[rep.collection] || "The compiler"}'s own note, in the book:</span>
    <span class="ar" lang="ar" dir="rtl">${esc(rep.note)}</span>
    ${mursal ? `<span class="gloss">mursal: a link is missing from the chain, which weakens this chain.</span>` : ""}</div>`;
}
// One row per scholar, the same for every grader: who, the grade in his own
// words (with a plain gloss where it is one standard term), where it is
// printed, and his reasons one click away.
// Ibn Hajar's twelve ranks on the same colours as the hadith grades
const rankClass = (r) => (r == null ? "other" : r <= 3 ? "sahih" : r <= 5 ? "hasan" : r <= 9 ? "daif" : "mawdu");
function gradeRow({ by, who, sub, grade, cls, gloss, link, linkTitle, why, block }) {
  const ar = ARABIC.test(grade);
  const tag = by ? ` data-by="${esc(by)}"` : "";
  if (block) {
    // a long remark (the compiler's note): full width, three lines, click to read on
    return `<div class="grow"${tag}>
    <span class="gdot ${esc(cls)}" aria-hidden="true"></span>
    <span class="gwho">${esc(who)}${sub ? `<small>${esc(sub)}</small>` : ""}</span>
    <span class="gval ${esc(cls)}">${gloss ? `<em>${esc(gloss)}</em>` : ""}</span>
    ${link ? `<a class="glink" href="${esc(link)}" target="_blank" rel="noopener" title="${esc(linkTitle || "")}" aria-label="${esc(linkTitle || "source")}">↗</a>` : `<span></span>`}
    <span class="gblock gclamp ar" lang="ar" dir="rtl" role="button" tabindex="0" title="Click to read it all">${esc(grade)}</span>
  </div>`;
  }
  return `<div class="grow"${tag}>
    <span class="gdot ${esc(cls)}" aria-hidden="true"></span>
    <span class="gwho">${esc(who)}${sub ? `<small>${esc(sub)}</small>` : ""}</span>
    <span class="gval ${esc(cls)}">${ar ? `<span class="ar" lang="ar" dir="rtl">${esc(grade)}</span>` : `<b>${esc(grade)}</b>`}${gloss && gloss !== grade ? `<em>${esc(gloss)}</em>` : ""}</span>
    ${link ? `<a class="glink" href="${esc(link)}" target="_blank" rel="noopener" title="${esc(linkTitle || "")}" aria-label="${esc(linkTitle || "source")}">↗</a>` : `<span></span>`}
    ${why ? `<details class="gwhy"><summary>${esc(why.label)}</summary>${ARABIC.test(why.text) ? `<span class="ar" lang="ar" dir="rtl">${esc(why.text)}</span>` : `<span class="en">${esc(why.text)}</span>`}</details>` : ""}
  </div>`;
}
function gradeCard({ title, rows, badge, foot, picker }) {
  return `<div class="gcard"><div class="gcard-head"><span>${esc(title)}</span>${badge || ""}</div>${picker || ""}${rows.join("")}${foot ? `<div class="gcard-foot">${foot}</div>` : ""}</div>`;
}
// Why a scholar has no grade on a report: only what the two sites show.
function noGrade(by, rep) {
  if (by === "compiler") return `No remark by ${COMPILER_NAME[rep.collection] || "the compiler"} is recorded under this report in our source.`;
  const name = GRADER[by] || by;
  if (BOOK_RULING[rep.collection]) {
    return `No grade by ${name} is printed for this report: sunnah.com and islamicurdubooks.com do not grade the two Sahihs report by report.`;
  }
  if (by === "darussalam" && rep.collection === "SD") return "For Sunan Abi Dawud, sunnah.com prints al-Albani's grade, not Darussalam's.";
  return `No grade by ${name} is printed for this report on sunnah.com or islamicurdubooks.com.`;
}
function gradingHtml(rep) {
  if (!rep) return "";
  const grades = [...(rep.grades || [])].sort((a, b) => GRADER_ORDER.indexOf(a.by) - GRADER_ORDER.indexOf(b.by));
  const twice = new Set(grades.map((g) => g.by).filter((b, i, a) => a.indexOf(b) !== i));
  const site = (g) => (g.by === "darussalam" || !ARABIC.test(g.grade) ? "sunnah.com" : "islamicurdubooks.com");
  const book = BOOK_RULING[rep.collection];
  const compiler = COMPILER_NAME[rep.collection] || "The compiler";
  const rows = [];
  if (book) {
    // who says Sahih: the compiler, by putting it in his Sahih, and the scholars who accepted the book
    rows.push(gradeRow({
      by: "compiler", who: compiler, sub: "the compiler, in his Sahih", grade: "Sahih", gloss: "authentic", cls: "sahih",
      link: rep.source, linkTitle: "the report in the book (open the source page)",
      why: { label: "why this is his grade", text: `${compiler} put in his Sahih only reports he held authentic, so its place in the book is his own verdict on it.` },
    }));
    rows.push(gradeRow({
      by: "consensus", who: "The scholars of hadith", sub: "accepted the whole book", grade: "Sahih", gloss: "authentic", cls: "sahih",
      link: rep.source, linkTitle: "the ruling islamicurdubooks.com prints under this hadith (open the page)",
      why: { label: "the ruling as printed", text: book.ruling },
    }));
  }
  for (const g of grades) {
    rows.push(gradeRow({
      by: g.by, who: GRADER[g.by] || g.by, sub: twice.has(g.by) ? site(g) : "", grade: g.grade, cls: g.class,
      gloss: GLOSS[g.grade.trim()], link: site(g) === "sunnah.com" ? rep.url : rep.source,
      linkTitle: `${GRADER_NOTE[g.by] || ""} (open ${site(g)})`,
      why: gradeNotes?.[rep.idx]?.[g.by] ? { label: g.by === "zubair_ali_zai" ? "his reasons and source" : "where he grades it", text: gradeNotes[rep.idx][g.by] } : null,
    }));
  }
  if (rep.note) {
    const mursal = /مرسل/.test(rep.note.replace(/[ً-ْٰ]/g, ""));
    rows.push(gradeRow({
      by: "compiler", who: compiler, sub: "the compiler's own note", grade: rep.note,
      cls: "note", gloss: mursal ? "mursal: a link is missing from the chain" : "", link: rep.source, block: true,
      linkTitle: "the note as it stands in the book (open the source page)",
    }));
  }
  if (!rows.length) {
    return gradeCard({ title: "Grading", rows: [`<div class="gnone">${esc(GRADING[rep.collection] || "")}</div>`],
      foot: "ISNAD does not grade reports." });
  }
  // the scholar picker: every grader, with what he says here or "no grade"
  const short = (g) => GLOSS[g.grade.trim()] || g.grade;
  const opts = [["all", "All scholars"]];
  if (book) opts.push(["compiler", `${compiler} (the compiler): Sahih`], ["consensus", "The scholars of hadith: Sahih"]);
  for (const by of GRADER_ORDER) {
    const gs = grades.filter((g) => g.by === by);
    opts.push([by, `${GRADER[by]}: ${gs.length ? [...new Set(gs.map(short))].join(" / ") : "no grade"}`]);
    if (!gs.length) rows.push(`<div class="gnone" data-by="${esc(by)}" hidden>${esc(noGrade(by, rep))}</div>`);
  }
  if (!book) {
    opts.push(["compiler", `${compiler} (the compiler): ${rep.note ? "his note" : "no remark"}`]);
    if (!rep.note) rows.push(`<div class="gnone" data-by="compiler" hidden>${esc(noGrade("compiler", rep))}</div>`);
  }
  const picker = `<label class="gpick-bar"><span>Scholar</span><select class="gpick" aria-label="Show one scholar's grade">${
    opts.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join("")}</select></label>`;
  const sites = [...new Set(grades.map(site))];
  const classes = new Set(grades.map((g) => g.class));
  const differ = (classes.has("sahih") || classes.has("hasan")) && (classes.has("daif") || classes.has("mawdu"));
  if (book) {
    return gradeCard({
      title: "Grading", rows, picker,
      foot: `The two Sahihs carry no grade per report: the scholars accepted both books as authentic, and
        islamicurdubooks.com prints this ruling under every report. It covers the connected reports, not a
        citation without a full chain (mu'allaq). ISNAD does not grade reports.`,
    });
  }
  return gradeCard({
    title: "Grading", rows, picker,
    badge: differ ? `<span class="gdiffer">Scholars differ</span>` : "",
    foot: (twice.size ? `<span class="warn-note">The two sites print ${[...twice].map((b) => esc(GRADER[b] || b)).join(", ")}'s grade differently; one has copied it wrong.</span> ` : "") +
      (grades.length ? `Each grade is the named scholar's${sites.length ? `, as printed on ${sites.join(" and ")}` : ""}. ` : "") +
      "ISNAD does not grade reports.",
  });
}

// ------------------------------------------------------------- explore
function featured() {
  // by id, so each chip shows the report's citable label
  const lab = (id, note) => { const r = G.reportById.get(id); return r ? `${r.label}${note ? " · " + note : ""}` : null; };
  const items = [
    [lab("SB-HD0001", "intentions"), "SB-HD0001"],
    [lab("SM-HD4927", "intentions"), "SM-HD4927"],
    [lab("SN-HD0075", "three routes (tahwil)"), "SN-HD0075"],
    [lab("SD-HD5261", "a gap the dates reveal"), "SD-HD5261"],
    ["A large family", null],
  ];
  const big = G.families.find((f) => f.collections.length === 6 && f.size >= 18);
  if (big) items[4][1] = G.membersOf.get(big.id)[0].id;
  $("#featured").innerHTML = items.filter((x) => x[0] && x[1]).map(([t, q]) => `<button class="chip" data-q="${esc(q)}">${esc(t)}</button>`).join("");
  $("#featured").addEventListener("click", (e) => e.target.dataset.q && traceReport(findReport(e.target.dataset.q)));
  $("#report-go").addEventListener("click", () => {
    const q = $("#report-q").value.trim();
    if (!q) return;
    const r = findReport(q);
    if (r) return traceReport(r);
    // words, not a reference: the reader is quoting a hadith, so check it
    if (/[؀-ۿ]/.test(q) || q.split(/\s+/).length >= 4) {
      openTab("verify");
      $("#quote").value = q;
      $("#quote").dir = /[؀-ۿ]/.test(q) ? "rtl" : "ltr";
      return runVerify();
    }
    $("#family").innerHTML = `<div class="note warn-note">No report "${esc(q)}". Type a book and a number, like <b>bukhari 1</b> or <b>abu dawud 3</b>. To check a quotation, use the Verify tab.</div>`;
  });
  $("#report-q").addEventListener("keydown", (e) => e.key === "Enter" && $("#report-go").click());
  $("#narrator-q").addEventListener("input", (e) => {
    const hits = findNarrators(e.target.value);
    $("#narrator-hits").innerHTML = hits.map((n) =>
      `<li data-i="${n.idx}"><span>${esc(n.dname || n.name)} <span class="sub" style="color:var(--faint)">· gen ${n.gen ?? "?"} · ${n.versions} reports</span></span><span class="ar">${esc(n.name_ar)}</span></li>`).join("");
  });
  $("#narrator-hits").addEventListener("click", (e) => {
    const li = e.target.closest("li");
    if (!li) return;
    setMode("galaxy");
    selectStar(+li.dataset.i);
  });
}

async function traceReport(rep) {
  if (!rep) return;
  await gradeNotesReady;
  openTab("explore");
  $("#report-q").value = rep.label; // the box always names what is open
  if (!relateReady) {
    $("#family").innerHTML = `<div class="note">Relate is still loading the report families in this tab…</div>`;
    await towerReady;
  }
  const members = rep.family ? G.membersOf.get(rep.family) : [rep];
  $("#family").innerHTML = `<div class="note">Loading ${members.length} version${members.length > 1 ? "s" : ""} into Relate…</div>`;
  mode = "tower";
  document.querySelectorAll(".modes button").forEach((b) => {
    b.classList.toggle("on", b.dataset.mode === "tower");
    b.setAttribute("aria-pressed", b.dataset.mode === "tower");
  });
  showGalaxy(false);
  drift("tower");
  legend("tower");
  $("#hud").classList.add("hidden");
  $("#card").classList.add("hidden");
  await openFamily(members, rep.label);
  showTower(true);
  history.replaceState(null, "", "#" + rep.id);

  const colls = [...new Set(members.map((m) => m.collection))];
  let layers = [], pivots = [], carriers = [];
  if (rep.family) {
    layers = await query("transmission_breadth", { family: rep.family });
    carriers = await query("pivot_narrators", { family: rep.family });
    pivots = carriers.filter((p) => p.pivot);
  }
  // one-click surgery: the last pivot (the bottleneck) and the busiest
  // non-pivot narrators (where redundancy, if any, shows)
  const lastPivot = pivots[pivots.length - 1];
  const others = carriers.filter((c) => !c.pivot).sort((a, b) => b.versions - a.versions).slice(0, 4);
  const surgeryChips = [lastPivot, ...others].filter(Boolean);
  const full = layers.filter((l) => l.covers_all && l.generation != null);
  const singles = full.filter((l) => l.breadth === 1).map((l) => l.generation);
  const narrow = full.length ? Math.min(...full.map((l) => l.breadth)) : null;
  const widest = Math.max(1, ...layers.map((l) => l.breadth));
  const profile = narrow === 1
    ? `<b>Gharib</b> (rare) at gen ${singles.join(", ")}: a single narrator carries every version there. Rare, not weak.`
    : narrow === 2 ? `<b>ʿAziz</b>: at least two narrators at every generation.`
    : narrow ? `<b>Widespread</b>: at least ${narrow} narrators at every generation in these six books.` : "";
  $("#family").innerHTML = `
    <div class="fam-head"><div class="title">${esc(rep.label)}</div>
      <div class="sub">${members.length} version${members.length > 1 ? "s" : ""} in ${colls.length} book${colls.length > 1 ? "s" : ""}${rep.url ? ` · <a href="${esc(rep.url)}" target="_blank" rel="noopener">sunnah.com ↗</a>` : ""}${rep.shamela ? ` · Shamela no. ${esc(rep.shamela)}` : ""}</div>
      <div class="fam-grade">${gradingHtml(rep)}</div>
      ${rep.refers && G.reportById.get(rep.refers) ? `<div class="note">No wording of its own: another chain for ${esc(G.reportById.get(rep.refers).label)} ("with this isnad").</div>` : ""}
      ${profile ? `<div class="shape">${profile}</div>` : ""}
      ${layers.length ? `<details class="fold"><summary>Narrators at each generation</summary>${GEN_NOTE}<div class="breadth">${layers.map((l) => `
        <div class="brow ${l.covers_all && l.breadth === 1 ? "single" : ""} ${l.covers_all ? "" : "partial"}" title="${esc(l.narrators.join(", "))}">
          <span>gen ${l.generation ?? "?"}</span><div class="bar" style="width:${Math.max(4, (l.breadth / widest) * 100)}%"></div><span>${l.breadth}</span></div>`).join("")}</div></details>` : ""}
      ${surgeryChips.length ? `<h3>Remove one narrator</h3><div class="hint">Does the report still reach us without them? Pick one, or click anyone in the tower.</div><div class="chips" id="cuts">${surgeryChips.map((c) =>
        `<button class="chip" data-cut="${esc(c.id)}">${esc(c.name)}</button>`).join("")}
        <button class="chip ghost" data-cut="">Restore</button></div>` : ""}
      <div id="checks"></div>
    </div>`;
  $("#examples").open = false;
  hopChecks(rep);
  const cuts = $("#cuts");
  if (cuts) cuts.addEventListener("click", async (e) => {
    const id = e.target.dataset.cut;
    if (id === undefined) return;
    if (!id) { restore(); $("#hud").classList.add("hidden"); $("#card").classList.add("hidden"); return; }
    restore();
    const n = G.byId.get(id);
    card(n, { through: carriers.find((c) => c.id === id)?.versions, total: members.length });
    await cut(n);
  });
}

// What supports each hop of the selected report, and which hops the recorded
// dates cannot support (hop_evidence.cypher; needs the TAUGHT links, which
// Relate loads last).
async function hopChecks(rep) {
  await linksReady;
  const rows = await query("hop_evidence", { id: rep.id });
  const el = $("#checks");
  if (!el || !rows.length) return;
  const count = (e) => rows.filter((r) => r.evidence === e).length;
  const bad = rows.filter((r) => r.chronology === "impossible" || r.chronology === "implausible");
  const who = (id) => G.byId.get(id);
  el.innerHTML = `<h3>Checks on this chain</h3>
    <div class="note">${rows.length} links between narrators: <b>${count("attested")}</b> confirmed by the biographical dictionaries${count("recurrent") ? `, <b>${count("recurrent")}</b> found in two or more books` : ""}${count("recorded") ? `, <b>${count("recorded")}</b> only in the chains` : ""}.</div>` +
    (bad.length ? bad.map((r) => {
      const t = who(r.teacher), s = who(r.student);
      return `<div class="flag"><b>${r.chronology === "impossible" ? "Dates don't fit" : "Dates barely fit"}:</b> ${esc(r.teacher_name)} (d. ${t?.died ?? "?"} AH) → ${esc(r.student_name)}${s?.born != null ? ` (born ${year(s.born)})` : ` (d. ${s?.died ?? "?"} AH)`}. A link may be missing here: a known break, or the source data's reading. A question for the sources, not a verdict.</div>`;
    }).join("") : `<div class="note ok-note">✓ No link is contradicted by the recorded dates.</div>`);
}

async function cut(n) {
  const res = await remove(n.id);
  const hud = $("#hud");
  hud.className = "hud " + (res.surviving === 0 ? "dead" : "alive");
  hud.innerHTML = `<div class="big">${res.surviving}<span class="of"> / ${res.total}</span></div>
    <div class="sub">versions keep a complete route without ${esc(n.name)}</div>`;
}

// ------------------------------------------------------- narrator card
// Grades and dates come from the biographical dictionary entry this
// narrator was matched to; say how sure that match is.
const LINK_NOTE = {
  high: "Matched to the dictionary entry with high confidence (name, generation and teachers agree).",
  medium: "Matched to the dictionary entry with medium confidence: the grade may belong to a namesake. Check before relying on it.",
};
// AH years; before the Hijra as BH
const year = (y) => (y < 0 ? `${-y} BH` : `${y} AH`);
// the year the card shows, with the spread of the dictionaries' opinions
function died(n) {
  if (n.died != null) {
    const spread = n.died_min != null && n.died_max != null && n.died_min !== n.died_max;
    return ` · died ${year(n.died)}${spread ? ` <span class="spread" title="${esc(n.died_src || "")}">(opinions ${n.died_min}–${n.died_max})</span>` : ""}`;
  }
  return n.died_min != null ? ` · died between ${n.died_min} and ${year(n.died_max)}` : "";
}
function card(n, extra = {}) {
  if (!n) return;
  const rank = n.rank ? G.meta.ranks[n.rank] : null;
  const inTower = mode === "tower";
  const verdict = n.mixed ? `<span style="color:#e9c27a">critics disagree</span>`
    : rank ? `<span style="color:${rankColor(n.rank)}">${esc(n.rank_label || rank.en)}</span>` : "";
  const shortAr = n.grade_ar && n.grade_ar.length <= 28;
  $("#card").innerHTML = `<button class="x" aria-label="Close">×</button>
    <div class="name">${esc(n.dname || n.name)}${n.exact === false ? ` <span class="approx" title="Rendered letter by letter: the Arabic name is the record">approx. spelling</span>` : ""}</div>
    <div class="name-ar" lang="ar">${esc(n.name_ar)}</div>
    <div class="meta">gen ${n.gen ?? "?"}${died(n)}${n.cityObj ? ` · ${esc(n.cityObj.name)}` : ""}</div>
    ${gradeCard({ title: "Critics on this narrator", badge: n.link === "medium" ? `<span class="gdiffer" title="${esc(LINK_NOTE.medium)}">match uncertain</span>` : "",
      rows: n.grade_ar || n.grade_d_ar ? [
        n.grade_ar ? gradeRow({ who: "Ibn Hajar", sub: "Taqrib al-Tahdhib", grade: n.mixed ? "critics disagree" : (n.rank_label || rank?.en || n.grade_ar),
          cls: n.mixed ? "other" : rankClass(n.rank), why: { label: "his words", text: n.grade_ar } }) : "",
        n.grade_d_ar ? gradeRow({ who: "al-Dhahabi", sub: "al-Kashif", grade: n.grade_d_ar, cls: "other" }) : "",
      ] : [`<div class="gnone">No dictionary entry linked to this narrator.</div>`] })}
    ${inTower && extra.through != null ? `<div class="dep">On <b>${extra.through}</b> of the ${extra.total} versions of this report.</div>` : ""}
    ${extra.teachers != null ? `<div class="dep"><b>${extra.teachers}</b> teachers (gold) and <b>${extra.students}</b> students (green) in the chains.</div>` : ""}
    <div class="row">${inTower ? `<button class="danger" id="cut">Remove from this report</button><button id="undo">Restore</button>`
      : n.top ? `<button id="ntop">Trace their most widely transmitted report →</button>` : ""}</div>
    <details class="fold"><summary>More about this narrator</summary>
      ${n.link && n.link !== "none" ? `<div class="link-conf ${n.link}">${LINK_NOTE[n.link]}</div>` : ""}
      <div class="link-conf">Generation ${n.tabaqa != null ? "as Ibn Hajar gives it" : "from the source data (no linked entry in Ibn Hajar)"}.</div>
      <div class="link-conf">On a complete route of <b>${(n.touched || 0).toLocaleString()}</b> reports in the six books; <b>${(n.sole || 0).toLocaleString()}</b> rest on this narrator alone.</div>
    </details>`;
  $("#card").classList.remove("hidden");
  $("#card .x").onclick = () => { $("#card").classList.add("hidden"); clearSelection(); };
  if (!inTower && n.top) $("#ntop").onclick = () => traceReport(G.reportById.get(n.top));
  if (inTower) {
    $("#cut").onclick = () => cut(n);
    $("#undo").onclick = () => { restore(); $("#hud").classList.add("hidden"); };
  }
}
onGalaxy("select", (n, extra) => card(n, extra));
onTower("select", (n, extra) => card(n, extra));

document.addEventListener("click", (e) => {
  const t = e.target.closest(".gclamp");
  if (t) t.classList.toggle("open");
});
document.addEventListener("change", (e) => {
  const pick = e.target.closest?.(".gpick");
  if (!pick) return;
  const v = pick.value;
  pick.closest(".gcard").querySelectorAll("[data-by]").forEach((el) => {
    el.hidden = v === "all" ? el.classList.contains("gnone") : el.dataset.by !== v;
  });
});
document.addEventListener("keydown", (e) => {
  if ((e.key === "Enter" || e.key === " ") && e.target.classList?.contains("gclamp")) { e.preventDefault(); e.target.classList.toggle("open"); }
});
const tip = $("#tooltip");
function tooltip(html) {
  if (!html) return tip.classList.add("hidden");
  tip.innerHTML = html;
  tip.classList.remove("hidden");
}
window.addEventListener("pointermove", (e) => {
  tip.style.left = e.clientX + 14 + "px";
  tip.style.top = e.clientY + 14 + "px";
});
onGalaxy("hover", (n) => tooltip(n && `${esc(n.name)}<span class="ar">${esc(n.name_ar)}</span>gen ${n.gen ?? "?"} · ${n.versions} reports${n.cityObj ? " · " + esc(n.cityObj.name) : ""}`));
onTower("hover", (h) => {
  if (!h) return tooltip(null);
  if (h.id.startsWith("COMPILER:")) return tooltip(esc(COLLECTIONS[h.id.split(":")[1]]));
  const n = h.narrator;
  tooltip(`${esc(n?.name)}<span class="ar">${esc(n?.name_ar)}</span>gen ${n?.gen ?? "?"}${n?.died ? " · d. " + n.died + " AH" : ""} · on ${h.through} version(s)`);
});

// --------------------------------------------------------------- cypher
async function cypherTab() {
  const sel = $("#q-name");
  sel.innerHTML = QUERY_NAMES.map((n) => `<option>${n}</option>`).join("") + `<option value="__custom">custom…</option>`;
  const defaults = {
    transmission_breadth: { family: "F-SB-HD0001" }, pivot_narrators: { family: "F-SB-HD0001" },
    chain_surgery: { family: "F-SB-HD0001", remove: "HN08272" }, trace_routes: { id: "SB-HD0001" },
    weakest_link: { id: "SB-HD0001" }, hop_evidence: { id: "SB-HD0001" }, chronology_flags: { limit: 10 },
    search_matn_ar: { q: "انما الاعمال بالنيات", limit: 5 }, search_text_en: { q: "intentions reward deeds", limit: 5 },
  };
  const load = async () => {
    const name = sel.value;
    if (name === "__custom") {
      $("#q-text").value = "MATCH (t:Narrator)-[a:TAUGHT]->(s:Narrator)\nWHERE a.evidence = 'attested'\nRETURN t.name_en AS teacher, s.name_en AS student, a.versions AS reports\nORDER BY reports DESC LIMIT 10";
      $("#q-params").value = "{}";
      return;
    }
    $("#q-text").value = await queryText(name);
    $("#q-params").value = JSON.stringify(defaults[name] || {});
  };
  sel.addEventListener("change", load);
  await load();
  $("#q-run").addEventListener("click", async () => {
    const out = $("#q-result");
    try {
      const name = sel.value;
      const params = JSON.parse($("#q-params").value || "{}");
      if (name === "chain_surgery" || name === "transmission_breadth" || name === "pivot_narrators" || name === "trace_routes" || name === "weakest_link" || name === "hop_evidence") {
        // these walk TRANSMITTED hops, which the page loads per report family
        const fam = params.family || G.reportById.get(params.id)?.family;
        const members = fam ? G.membersOf.get(fam) : [G.reportById.get(params.id)].filter(Boolean);
        if (members.length) await import("./db.js").then((d) => d.loadHops(members.map((m) => m.idx), fam || members[0].id));
      }
      if (name === "search_text_en") await import("./db.js").then((d) => d.loadEnglish());
      const t = performance.now();
      const rows = await cypher($("#q-text").value, params, name === "__custom" ? "custom query" : name);
      out.innerHTML = `<div class="timing">${rows.length} rows · ${(performance.now() - t).toFixed(1)} ms round trip · Relate WASM</div>` + table(rows);
    } catch (e) {
      out.innerHTML = `<div class="err">${esc(e.message)}</div>`;
    }
  });
}
function table(rows) {
  if (!rows.length) return `<div class="note">No rows.</div>`;
  const cols = Object.keys(rows[0]);
  const cell = (v) => esc(typeof v === "object" && v !== null ? JSON.stringify(v) : v);
  return `<table class="rows"><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr>` +
    rows.slice(0, 200).map((r) => `<tr>${cols.map((c) => `<td>${cell(r[c])}</td>`).join("")}</tr>`).join("") + `</table>`;
}
function renderLog() {
  $("#q-log").innerHTML = queryLog.slice(0, 20).map((e) => `<li><b>${esc(e.label)}</b> · ${e.rows} rows · ${e.ms.toFixed(1)} ms</li>`).join("");
}

// ---------------------------------------------------------------- deep links
function route(hash) {
  const rep = findReport(hash) || G.reportById.get(hash);
  if (rep) traceReport(rep);
}
window.addEventListener("hashchange", () => route(location.hash.slice(1)));
window.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { $("#card").classList.add("hidden"); restore(); $("#hud").classList.add("hidden"); }
  if (e.key === " " && e.target === document.body) controls.autoRotate = !controls.autoRotate;
});

start();
