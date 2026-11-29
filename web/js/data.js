// The exported graph as plain arrays for rendering. (The worker loads the
// same files into Relate; the main thread only needs positions and labels.)

import { DATA_BASE } from "./db.js";

const objects = ({ cols, rows }) => rows.map((r) => Object.fromEntries(cols.map((c, i) => [c, r[i]])));
const get = async (f) => (await fetch(`${DATA_BASE}/${f}`)).json();

export const REGIONS = {
  hijaz: { name: "Hijaz & Arabia", color: "#f2c75c" },
  iraq: { name: "Iraq", color: "#4fd1e0" },
  sham: { name: "al-Sham & Jazira", color: "#ae8cff" },
  egypt: { name: "Egypt & the West", color: "#ff9a5c" },
  east: { name: "Iran, Khurasan & beyond", color: "#5f8dff" },
  yemen: { name: "Yemen", color: "#ff6f91" },
  unknown: { name: "No recorded city", color: "#7d8596" },
};
// order around the galaxy, west to east
export const SECTORS = ["egypt", "sham", "hijaz", "yemen", "iraq", "east"];

export function regionOf(city) {
  if (!city) return "unknown";
  const { lat, lon } = city;
  if (lon < 34) return "egypt";
  if (lat < 17) return "yemen";
  if (lon >= 48.3) return "east";
  if (lat >= 29 && lon < 42) return "sham";
  if (lat >= 29) return "iraq";
  return "hijaz";
}

export const RANK_COLORS = {
  1: "#f6e3a1", 2: "#f2c75c", 3: "#3ccf9a", 4: "#7fd6b4", 5: "#d8c25a", 6: "#e7a33d",
  7: "#e08a3a", 8: "#ec6a5b", 9: "#c9575e", 10: "#ec4b55", 11: "#ff3b4a", 12: "#ff2244",
};
export const rankColor = (r) => RANK_COLORS[r] || "#8a93a3";

export const COLLECTIONS = {
  SB: "Sahih al-Bukhari", SM: "Sahih Muslim", SD: "Sunan Abi Dawud",
  JT: "Jami at-Tirmidhi", SN: "Sunan an-Nasa'i", IM: "Sunan Ibn Majah",
};

export const G = { ready: false };

// sunnah.com link for a citable label ("Sahih Muslim 2905a"); none for the
// few reports no sunnah.com entry matched ("…, source no. 2731")
const SLUG = { SB: "bukhari", SM: "muslim", SD: "abudawud", JT: "tirmidhi", SN: "nasai", IM: "ibnmajah" };
function sunnahUrl(code, label) {
  if (/ no\. \d+$/.test(label)) return null;
  if (label.includes("Introduction")) return `https://sunnah.com/${SLUG[code]}/introduction`;
  const m = label.slice(COLLECTIONS[code].length).match(/\d+[a-z]?/i);
  return m ? `https://sunnah.com/${SLUG[code]}:${m[0].toLowerCase()}` : null;
}
// the source page the report's text and chain were taken from
const BOOK = { SB: 1, SM: 2, SD: 3, IM: 4, SN: 5, JT: 6 };
const sourceUrl = (code, n) => `https://islamicurdubooks.com/hadith/hadith-.php?tarqeem=1&bookid=${BOOK[code]}&hadith_number=${n}`;

export async function loadData() {
  const [meta, nar, links, cities, fams, reps] = await Promise.all([
    get("meta.json"), get("narrators.json"), get("links.json"), get("cities.json"),
    get("families.json"), get("reports.json"),
  ]);
  G.meta = meta;
  G.cities = new Map(objects(cities).map((c) => [c.key, c]));
  G.narrators = objects(nar).map((n, i) => {
    const city = G.cities.get(n.city);
    return { ...n, idx: i, cityObj: city, region: regionOf(city) };
  });
  G.byId = new Map(G.narrators.map((n) => [n.id, n]));
  G.links = links.rows.map((r) => ({ t: r[0], s: r[1], versions: r[2], evidence: links.evidence[r[3]],
    chronology: links.chronology[r[4]], collections: r[5], gap: r[6], reconOnly: !!r[7] }));
  G.families = objects(fams);
  G.familyById = new Map(G.families.map((f, i) => [f.id, { ...f, idx: i }]));
  // a named scholar's grade, as sunnah.com prints it (the four Sunan):
  // {by, grade, class}, by = albani | darussalam
  const gradeTable = reps.grades ? objects(reps.grades) : [];
  G.reports = objects(reps).map((r, i) => {
    const label = r.label || `${COLLECTIONS[r.collection]} ${r.number}`;
    return {
      ...r, idx: i, family: r.family >= 0 ? G.families[r.family].id : null, reconstructed: !!r.reconstructed,
      label, url: sunnahUrl(r.collection, label), source: sourceUrl(r.collection, r.number),
      grades: (r.grades || []).map((k) => gradeTable[k]),
    };
  });
  G.reportById = new Map(G.reports.map((r) => [r.id, r]));
  // look-ups by the citable number ("muslim 2905a", "muslim 2905") first,
  // then by the source's Shamela number (differs for Muslim and an-Nasa'i)
  G.reportByRef = new Map(G.reports.map((r) => [`${r.collection}:${r.number}`, r]));
  G.reportByCite = new Map();
  for (const r of G.reports) {
    if (!r.url || r.label.includes("Introduction")) continue; // no citable number
    const nums = r.label.slice(COLLECTIONS[r.collection].length).match(/\d+[a-z]?/gi) || [];
    for (const n of nums) {
      for (const key of [n.toLowerCase(), n.replace(/[a-z]$/i, "")]) {
        if (!G.reportByCite.has(`${r.collection}:${key}`)) G.reportByCite.set(`${r.collection}:${key}`, r);
      }
    }
  }
  G.membersOf = new Map();
  for (const r of G.reports) {
    if (!r.family) continue;
    if (!G.membersOf.has(r.family)) G.membersOf.set(r.family, []);
    G.membersOf.get(r.family).push(r);
  }
  G.ready = true;
  return G;
}

const ALIASES = {
  SB: ["sb", "bukhari", "al-bukhari", "sahih al-bukhari", "sahih bukhari"],
  SM: ["sm", "muslim", "sahih muslim"],
  SD: ["sd", "abu dawud", "abi dawud", "sunan abi dawud", "sunan abu dawud", "dawud"],
  JT: ["jt", "tirmidhi", "at-tirmidhi", "al-tirmidhi", "jami at-tirmidhi"],
  SN: ["sn", "nasai", "nasa'i", "an-nasa'i", "al-nasa'i", "sunan an-nasa'i"],
  IM: ["im", "ibn majah", "sunan ibn majah", "majah"],
};
const ALIAS = Object.fromEntries(Object.entries(ALIASES).flatMap(([c, xs]) => xs.map((x) => [x, c])));

// "bukhari 1", "muslim 2905a", "muslim shamela 7292", "SB-HD0001" -> report
export function findReport(q) {
  q = q.trim();
  if (G.reportById.has(q.toUpperCase())) return G.reportById.get(q.toUpperCase());
  const m = q.match(/^\s*(.+?)[\s:#-]*(\d+)\s*([a-z]?)\s*$/i);
  if (!m) return null;
  let name = m[1].trim().toLowerCase();
  const shamela = name.endsWith("shamela");
  name = name.replace(/shamela$/, "").trim().replace(/[:#]$/, "").trim();
  const code = ALIAS[name];
  if (!code) return null;
  const num = m[2], letter = m[3].toLowerCase();
  if (!shamela) {
    const hit = G.reportByCite.get(`${code}:${num}${letter}`) || G.reportByCite.get(`${code}:${num}`);
    if (hit) return hit;
  }
  return G.reportByRef.get(`${code}:${num}`) || null;
}

// light client-side name search over the narrator list
export function findNarrators(q, limit = 12) {
  const s = q.trim().toLowerCase().replace(/['’]/g, "");
  if (s.length < 2) return [];
  const arabic = /[؀-ۿ]/.test(q);
  const fold = (x) => (x || "").replace(/[ً-ٰٟـ]/g, "").replace(/[أإآ]/g, "ا").replace(/ى/g, "ي").replace(/ة/g, "ه");
  const qq = arabic ? fold(q.trim()) : s;
  const scored = [];
  for (const n of G.narrators) {
    const hay = arabic ? fold(n.name_ar) : (n.name || "").toLowerCase().replace(/['’]/g, "");
    const at = hay.indexOf(qq);
    if (at < 0) continue;
    scored.push([at === 0 ? 0 : 1, -(n.versions || 0), n]);
  }
  scored.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  return scored.slice(0, limit).map((x) => x[2]);
}
