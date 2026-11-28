// Relate, running in a Web Worker inside the page.
//
// The explorer never talks to a server. This worker boots Relate's
// WebAssembly build, loads the exported graph into an in-memory Relate
// database in stages (reporting progress), and then answers Cypher. The
// queries it runs are the same files in queries/ that the CLI, the Python
// package and the MCP server use.

import init, { RelateDb } from "../vendor/relate/relate.js";

let db = null;
const loadedFamilies = new Set();
let englishLoaded = false;
let hops = null; // flat int array: report, route, teacher, student (<0 = compiler)
let reports = null;
let narrators = null;
const COMPILERS = ["SB", "SM", "SD", "JT", "SN", "IM"];

const post = (msg) => self.postMessage(msg);
const progress = (stage, detail, pct) => post({ type: "progress", stage, detail, pct });

function exec(cypher, params) {
  const t = performance.now();
  const out = JSON.parse(db.execute(cypher, params ? JSON.stringify(params) : null));
  if (out.error) throw new Error(out.error);
  out.wall_ms = performance.now() - t;
  return out;
}

function batch(cypher, rows, size = 2000) {
  for (let i = 0; i < rows.length; i += size) exec(cypher, { rows: rows.slice(i, i + size) });
}

const getJSON = async (path) => (await fetch(path)).json();
const objects = ({ cols, rows }) => rows.map((r) => Object.fromEntries(cols.map((c, i) => [c, r[i]])));

async function boot(base) {
  const t0 = performance.now();
  progress("wasm", "Starting Relate (WebAssembly)", 2);
  await init();
  db = new RelateDb();

  progress("schema", "Creating indexes", 5);
  for (const s of [
    "CREATE INDEX narrator_id FOR (n:Narrator) ON (n.id)",
    "CREATE INDEX hadith_id FOR (h:Hadith) ON (h.id)",
    "CREATE INDEX family_id FOR (f:Family) ON (f.id)",
    "CREATE INDEX compiler_id FOR (c:Compiler) ON (c.id)",
  ]) exec(s);

  progress("narrators", "Loading 6,786 narrators", 8);
  narrators = objects(await getJSON(`${base}/narrators.json`));
  batch(
    "UNWIND $rows AS r CREATE (n:Narrator {id: r.id, name_en: r.name, popular_name: r.name_ar, generation: r.gen, " +
      "death_year: r.died, birth_year: r.born, rank_ibn_hajar: r.rank, grade_ibn_hajar: r.grade_ar, " +
      "rank_dhahabi: r.rank_d, versions: r.versions, city: r.city, touched: r.touched, sole: r.sole})",
    narrators,
  );
  exec(
    "UNWIND $rows AS r CREATE (c:Compiler {id: 'COMPILER:' + r, collection: r})",
    { rows: COMPILERS },
  );
  const meta = await getJSON(`${base}/meta.json`);
  for (const c of meta.collections) {
    exec("MATCH (x:Compiler {collection: $code}) SET x.name = $compiler", c);
  }

  // Stage 1: reports with their Arabic matn and a fulltext index. As soon as
  // this is in, the verification gate works.
  progress("reports", "Loading 34,457 reports with their Arabic texts", 18);
  const fams = objects(await getJSON(`${base}/families.json`));
  const [rep, ar] = await Promise.all([getJSON(`${base}/reports.json`), getJSON(`${base}/text_ar.json`)]);
  const names = { SB: "Sahih al-Bukhari", SM: "Sahih Muslim", SD: "Sunan Abi Dawud", JT: "Jami at-Tirmidhi",
    SN: "Sunan an-Nasa'i", IM: "Sunan Ibn Majah" };
  reports = rep.rows.map((r, i) => ({
    idx: i, id: r[0], collection: r[1], number: r[2], family: r[3] >= 0 ? fams[r[3]].id : null,
    routes: r[4], reconstructed: !!r[5], label: `${names[r[1]]} ${r[2]}`, matn_fold: ar[i] || null,
  }));
  batch(
    "UNWIND $rows AS r CREATE (h:Hadith {id: r.id, collection: r.collection, number: r.number, label: r.label, " +
      "family: r.family, routes: r.routes, reconstructed: r.reconstructed, seq: r.idx, matn_fold: r.matn_fold})",
    reports,
  );
  progress("fulltext", "Building the Arabic fulltext index", 48);
  exec("CREATE FULLTEXT INDEX matn_ar FOR (h:Hadith) ON EACH [h.matn_fold]");
  post({ type: "stage", name: "gate", ms: performance.now() - t0 });

  // Stage 2: families and chain roots, which the chain tower walks from.
  progress("families", "Linking 3,653 report families and chain roots", 62);
  batch("UNWIND $rows AS r CREATE (f:Family {id: r.id, size: r.size, collections: r.collections})", fams);
  batch(
    "UNWIND $rows AS r MATCH (h:Hadith {id: r.id}), (f:Family {id: r.family}) CREATE (h)-[:VERSION_OF]->(f)",
    reports.filter((r) => r.family),
  );
  // each route's first transmitter, as recorded by the store's ROOT {route} edges
  const rootRows = rep.rows.flatMap((r) => (r[8] || []).map((n, k) => ({ h: r[0], n: narrators[n].id, route: k })));
  batch("UNWIND $rows AS r MATCH (h:Hadith {id: r.h}), (n:Narrator {id: r.n}) CREATE (h)-[:ROOT {route: r.route}]->(n)", rootRows);
  hops = await getJSON(`${base}/hops.json`);
  post({ type: "stage", name: "tower", ms: performance.now() - t0 });

  // Stage 3: the 30K aggregated teacher -> student links with evidence.
  progress("links", "Loading 30,338 teacher → student links", 80);
  const links = await getJSON(`${base}/links.json`);
  const L = links.rows.map((r) => ({
    t: narrators[r[0]].id, s: narrators[r[1]].id, v: r[2],
    e: links.evidence[r[3]], c: links.chronology[r[4]], nc: r[5], gap: r[6],
  }));
  batch(
    "UNWIND $rows AS r MATCH (a:Narrator {id: r.t}), (b:Narrator {id: r.s}) " +
      "CREATE (a)-[:TAUGHT {versions: r.v, evidence: r.e, chronology: r.c, n_collections: r.nc, gap_years: r.gap}]->(b)",
    L,
  );

  const stats = exec("MATCH (n) RETURN count(n) AS nodes").rows[0];
  const rels = exec("MATCH ()-[r]->() RETURN count(r) AS rels").rows[0];
  progress("ready", "Ready", 100);
  post({ type: "ready", ms: performance.now() - t0, nodes: stats.nodes, rels: rels.rels });
}

async function ensureEnglish(base) {
  if (englishLoaded) return;
  englishLoaded = true;
  const en = await getJSON(`${base}/text_en.json`);
  batch(
    "UNWIND $rows AS r MATCH (h:Hadith {id: r.id}) SET h.text_en = r.t",
    Object.entries(en).map(([i, t]) => ({ id: reports[+i].id, t })),
  );
  exec("CREATE FULLTEXT INDEX text_en FOR (h:Hadith) ON EACH [h.text_en]");
}

// Load the TRANSMITTED hops of one family (or one report) on demand: the
// rest of the corpus' 208K hops stay out of memory until needed.
function ensureHops(reportIdxs, key) {
  if (loadedFamilies.has(key)) return 0;
  const want = new Set(reportIdxs);
  const rows = [];
  for (let i = 0; i < hops.length; i += 4) {
    if (!want.has(hops[i])) continue;
    const s = hops[i + 3];
    rows.push({
      h: reports[hops[i]].id, route: hops[i + 1], t: narrators[hops[i + 2]].id,
      s: s < 0 ? "COMPILER:" + COMPILERS[-s - 1] : narrators[s].id, c: s < 0,
    });
  }
  batch(
    "UNWIND [r IN $rows WHERE NOT r.c] AS r MATCH (t:Narrator {id: r.t}), (s:Narrator {id: r.s}) " +
      "CREATE (t)-[:TRANSMITTED {hadith: r.h, route: r.route}]->(s)",
    rows,
  );
  batch(
    "UNWIND [r IN $rows WHERE r.c] AS r MATCH (t:Narrator {id: r.t}), (s:Compiler {id: r.s}) " +
      "CREATE (t)-[:TRANSMITTED {hadith: r.h, route: r.route}]->(s)",
    rows,
  );
  loadedFamilies.add(key);
  return rows.length;
}

self.onmessage = async (e) => {
  const { id, op } = e.data;
  try {
    if (op === "boot") return await boot(e.data.base), post({ id, ok: true });
    if (op === "english") return await ensureEnglish(e.data.base), post({ id, ok: true });
    if (op === "hops") {
      const n = ensureHops(e.data.reports, e.data.key);
      return post({ id, ok: true, result: { loaded: n } });
    }
    if (op === "query") {
      const out = exec(e.data.cypher, e.data.params);
      return post({ id, ok: true, result: { rows: out.rows, columns: out.columns, ms: out.elapsed_ms, wall: out.wall_ms } });
    }
    throw new Error("unknown op " + op);
  } catch (err) {
    post({ id, ok: false, error: String(err && err.message ? err.message : err) });
  }
};
