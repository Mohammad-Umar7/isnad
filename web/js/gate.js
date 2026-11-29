// The verification gate, in the browser. A port of isnad/verify.py with the
// same verdicts and thresholds: candidates come from Relate's fulltext
// SEARCH (search_matn_ar.cypher / search_text_en.cypher), then each one is
// aligned word by word with the quotation.
//
//   VERIFIED   the wording occurs in a stored report and its chain resolves
//   ALTERED    a stored report matches closely but words were added/changed
//   NOT_FOUND  no report in the indexed collections carries this wording
//
// NOT_FOUND never claims fabrication, and paraphrases are not diffed.

import { query, loadEnglish, loadHops } from "./db.js";
import { G } from "./data.js";

const ARABIC = /[؀-ۿ]/;
const EN_STOP = new Set(("a an the and or of to in on for with by from at as is was were be been are it its this that " +
  "these those he she they them his her their him i me my we our you your said say says saying upon unto who whom " +
  "which what when then there so not no do did does has have had will would shall should may might can could").split(" "));
const AR_STOP = new Set(["و", "في", "من", "علي", "الي", "عن", "ان", "قال", "ما", "لا", "يا", "ثم", "فقال", "قالت", "او", "اذا", "لم", "قد"]);

export function fold(s) {
  return (s || "")
    .replace(/[ؐ-ًؚ-ٰٟۖ-ۭـ]/g, "")
    .replace(/[أإآٱ]/g, "ا").replace(/ى/g, "ي").replace(/ة/g, "ه").replace(/ؤ/g, "و").replace(/ئ/g, "ي")
    .replace(/[^\p{L}\p{N}\s]/gu, " ").replace(/\s+/g, " ").trim().toLowerCase();
}

export const language = (t) => {
  const letters = [...t].filter((c) => /\p{L}/u.test(c));
  if (!letters.length) return "en";
  return letters.filter((c) => ARABIC.test(c)).length / letters.length > 0.3 ? "ar" : "en";
};

// English editions differ in the honorific and in "Apostle" / "Messenger";
// neither is an alteration of the hadith (same rule as isnad/verify.py)
const EN_SAME = { apostle: "messenger", apostles: "messengers" };
const EN_SKIP = new Set(["pbuh", "saw", "saws", "swt"]);

function tokens(text, lang) {
  const out = [];
  for (const raw of (text || "").split(/\s+/)) {
    let norm = lang === "ar" ? fold(raw) : raw.toLowerCase().replace(/['’]/g, "").replace(/[^a-z0-9]/g, "");
    if (lang !== "ar") {
      if (norm.endsWith("s") && EN_SAME[norm.slice(0, -1)]) norm = norm.slice(0, -1);
      norm = EN_SAME[norm] || norm;
      if (EN_SKIP.has(norm)) continue;
    }
    if (norm) out.push({ show: raw, norm });
  }
  return out;
}

function searchTerms(q, lang) {
  const stop = lang === "ar" ? AR_STOP : EN_STOP;
  const words = [];
  const seen = new Set();
  for (const t of q) {
    if (stop.has(t.norm) || t.norm.length < 2 || seen.has(t.norm)) continue;
    seen.add(t.norm);
    words.push(t.norm);
  }
  const keep = new Set([...words].sort((a, b) => b.length - a.length).slice(0, 14));
  return words.filter((w) => keep.has(w)).join(" ");
}

// Topic search, for a reader who describes a hadith instead of quoting it
// ("asma bint abu bakr face and hands abu dawood"): drop name particles and
// book names, search the remaining words, and rank the reports by how many
// of them they contain (fulltext order breaks ties); a named book comes first.
const PARTICLES = new Set(["bint", "ibn", "bin", "abu", "abi", "umm", "ابن", "بن", "بنت", "ابو", "ابي", "ام"]);
const BOOK_WORDS = { bukhari: "SB", muslim: "SM", dawud: "SD", dawood: "SD", daud: "SD", dawd: "SD", tirmidhi: "JT",
  tirmizi: "JT", nasai: "SN", nasaai: "SN", majah: "IM", majah_: "IM", sunan: null, sahih: null, hadith: null, hadees: null };
async function topicSearch(q, lang, closeFirst) {
  const stop = lang === "ar" ? AR_STOP : EN_STOP;
  let book = null;
  const terms = [];
  for (const t of q) {
    if (t.norm in BOOK_WORDS) { book = BOOK_WORDS[t.norm] || book; continue; }
    if (stop.has(t.norm) || PARTICLES.has(t.norm) || t.norm.length < 2 || terms.includes(t.norm)) continue;
    terms.push(t.norm);
  }
  if (!terms.length) return [];
  const field = lang === "ar" ? "matn_fold" : "text_en";
  const rows = await query(lang === "ar" ? "search_matn_ar" : "search_text_en", { q: terms.join(" "), limit: 40 });
  const stem = (w) => (lang === "ar" ? w : w.replace(/(es|s)$/, ""));
  const want = terms.map(stem);
  const ranked = rows.map((h, rank) => {
    const have = new Set(tokens(h[field] || "", lang).map((t) => stem(t.norm)));
    const n = want.filter((w) => have.has(w)).length + (book && h.id.startsWith(book + "-") ? 0.5 : 0);
    return { h, n, rank };
  }).sort((a, b) => b.n - a.n || a.rank - b.rank).map((x) => x.h);
  const order = closeFirst ? [closeFirst, ...ranked.filter((h) => h.id !== closeFirst.id)] : ranked;
  return order.slice(0, 5).map((h) => ({ id: h.id, label: h.label, text: h[field] || "" }));
}

// longest common subsequence alignment -> matched pairs
function lcs(a, b) {
  const n = a.length, m = b.length;
  const dp = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--)
    for (let j = m - 1; j >= 0; j--)
      dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
  const pairs = [];
  let i = 0, j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) { pairs.push([i, j]); i++; j++; }
    else if (dp[i + 1][j] >= dp[i][j + 1]) i++;
    else j++;
  }
  return pairs;
}

function align(q, src) {
  const pairs = lcs(q.map((t) => t.norm), src.map((t) => t.norm));
  const blocks = [];
  for (const [i, j] of pairs) {
    const last = blocks[blocks.length - 1];
    if (last && last.i + last.size === i && last.j + last.size === j) last.size++;
    else blocks.push({ i, j, size: 1 });
  }
  const matched = pairs.length;
  const longest = Math.max(0, ...blocks.map((b) => b.size));
  const anchors = blocks.filter((b) => b.size >= Math.min(3, longest));
  const lo = anchors.length ? anchors[0].j : 0;
  const hi = anchors.length ? anchors[anchors.length - 1].j + anchors[anchors.length - 1].size : 0;
  return {
    matched, longest, coverage: q.length ? matched / q.length : 0,
    contiguous: q.length ? longest / q.length : 0, window: [lo, hi],
    precision: hi > lo ? matched / (hi - lo) : 0,
  };
}

function diff(q, src, [lo, hi]) {
  const s = src.slice(lo, hi);
  const pairs = lcs(s.map((t) => t.norm), q.map((t) => t.norm));
  const ops = [];
  let i = 0, j = 0;
  const push = (op, source, quote) => {
    const last = ops[ops.length - 1];
    if (last && last.op === op) { last.source += source ? " " + source : ""; last.quote += quote ? " " + quote : ""; }
    else ops.push({ op, source: source || "", quote: quote || "" });
  };
  for (const [pi, pj] of [...pairs, [s.length, q.length]]) {
    const dropped = s.slice(i, pi).map((t) => t.show).join(" ");
    const added = q.slice(j, pj).map((t) => t.show).join(" ");
    if (dropped && added) push("changed", dropped, added);
    else if (dropped) push("dropped", dropped, "");
    else if (added) push("added", "", added);
    if (pi < s.length) push("same", s[pi].show, q[pj].show);
    i = pi + 1; j = pj + 1;
  }
  return ops.map((o) => ({ ...o, source: o.source.trim(), quote: o.quote.trim() }));
}

export async function verify(raw) {
  const quote = (raw || "").trim().replace(/^["“”«»]+|["“”«»]+$/g, "").trim();
  const lang = language(quote);
  const q = tokens(quote, lang);
  const base = { quote, language: lang };
  if (q.length < 4) {
    if (lang !== "ar") await loadEnglish();
    return { ...base, verdict: "NOT_FOUND", related: q.length ? await topicSearch(q, lang, null) : [],
      reason: "Too short to check as a quotation: give at least four words of the text." };
  }

  let hits, field;
  if (lang === "ar") {
    hits = await query("search_matn_ar", { q: searchTerms(q, lang), limit: 25 });
    field = "matn_fold";
  } else {
    await loadEnglish();
    hits = await query("search_text_en", { q: searchTerms(q, lang), limit: 25 });
    field = "text_en";
  }
  const scored = hits.map((h) => {
    const src = tokens(h[field] || "", lang);
    const a = align(q, src);
    return { score: a.coverage * 0.7 + a.contiguous * 0.3, h, src, a };
  }).sort((x, y) => y.score - x.score);
  const candidates = scored.slice(0, 5).map(({ h, a }) => ({ id: h.id, label: h.label, coverage: a.coverage }));

  const scope = lang === "ar" ? "the Arabic texts of the six collections"
    : "the English translations in this store, which cover Sahih al-Bukhari and Sunan Abi Dawud only (for the other four books, paste the Arabic)";

  if (!scored.length || scored[0].a.matched < 4 || scored[0].a.coverage < 0.5) {
    return { ...base, verdict: "NOT_FOUND", candidates, related: await topicSearch(q, lang, null),
      reason: `No report in ${scope} carries this wording. That does not show the text is fabricated, only that it cannot be presented as sourced from these collections.` };
  }
  const best = scored[0];
  const rep = G.reportById.get(best.h.id);
  const match = {
    id: best.h.id, label: best.h.label, stored_text: best.h[field], language: lang, coverage: best.a.coverage,
    family: rep?.family, routes: rep?.routes, versions: rep?.family ? G.membersOf.get(rep.family).length : 1,
    collections: rep?.family ? G.familyById.get(rep.family).collections : [rep?.collection],
  };
  const exact = best.a.contiguous >= 0.97 || (best.a.coverage >= 0.98 && best.a.precision >= 0.95);
  // Prove the chain resolves: load this report's hops into Relate and walk
  // them with trace_routes.cypher, rather than trusting a stored count.
  let resolved = false;
  if (rep) {
    await loadHops([rep.idx], rep.id);
    const paths = await query("trace_routes", { id: rep.id });
    resolved = paths.length > 0;
    match.chain = paths[0]?.names || [];
    match.routes = paths.length;
  }
  if (exact && resolved) {
    return { ...base, verdict: "VERIFIED", match, candidates,
      reason: `The wording occurs in ${best.h.label}, and its chain resolves in the graph (${rep.routes} route${rep.routes > 1 ? "s" : ""}). This confirms the wording and where it is recorded, not the report's authenticity.` };
  }
  if (exact) return { ...base, verdict: "ALTERED", match, diff: [], reason: `The wording occurs in ${best.h.label}, but its chain does not resolve.` };
  const a = best.a;
  if (!(a.coverage >= 0.6 && a.precision >= 0.8 && a.matched >= 6 && a.longest >= 5)) {
    return { ...base, verdict: "NOT_FOUND", candidates, closest: match, related: await topicSearch(q, lang, best.a.contiguous >= 0.6 ? best.h : null),
      reason: `No stored report carries this wording closely enough to verify it as a quotation. It may be a paraphrase, another translation, or a description of a hadith: the reports below share its words.` };
  }
  const ops = diff(q, best.src, a.window);
  const added = ops.filter((d) => (d.op === "added" || d.op === "changed") && d.quote).map((d) => `“${d.quote}”`);
  return { ...base, verdict: "ALTERED", match, candidates, diff: ops,
    reason: `Closest report is ${best.h.label} (${Math.round(a.coverage * 100)}% of the quotation's words, in order), but the quotation ${added.length ? "adds or changes " + added.slice(0, 3).join(", ") : "differs from the stored text"}.` };
}
