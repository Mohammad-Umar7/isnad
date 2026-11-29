// Relate, running in a Web Worker inside the page.
//
// The explorer never talks to a server. This worker boots Relate's
// WebAssembly build, loads the exported graph into an in-memory Relate
// database in stages (reporting progress), and then answers Cypher. The
// queries it runs are the same files in queries/ that the CLI, the Python
// package and the MCP server use.

import init, { RelateDb } from "../vendor/relate/relate.js";

let db = null;
const loadedReports = new Set();
let englishLoaded = false;
let hops = null; // flat int array: report, route, teacher, student (<0 = compiler), flags
const HOP = 5;
// the gate can ask for a report's hops before the tower stage has fetched them
let hopsLoaded;
const hopsReady = new Promise((r) => (hopsLoaded = r));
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
  reports = objects(rep).map((r, i) => ({
    idx: i, id: r.id, collection: r.collection, number: r.number, family: r.family >= 0 ? fams[r.family].id : null,
    routes: r.routes, reconstructed: !!r.reconstructed, label: r.label, type: r.type, roots: r.roots || [],
    matn_fold: ar[i] || null, grades: r.grades || [],
  }));
  batch(
    "UNWIND $rows AS r CREATE (h:Hadith {id: r.id, collection: r.collection, number: r.number, label: r.label, " +
      "family: r.family, routes: r.routes, reconstructed: r.reconstructed, seq: r.idx, type: r.type, " +
      "matn_fold: r.matn_fold})",
    reports,
  );
  progress("fulltext", "Building the Arabic fulltext index", 48);
  exec("CREATE FULLTEXT INDEX matn_ar FOR (h:Hadith) ON EACH [h.matn_fold]");
  post({ type: "stage", name: "gate", ms: performance.now() - t0 });

  // Stage 2: families and chain roots, which the chain tower walks from.
  progress("families", `Linking ${fams.length.toLocaleString("en")} report families and chain roots`, 62);
  batch("UNWIND $rows AS r CREATE (f:Family {id: r.id, size: r.size, collections: r.collections})", fams);
  batch(
    "UNWIND $rows AS r MATCH (h:Hadith {id: r.id}), (f:Family {id: r.family}) CREATE (h)-[:VERSION_OF]->(f)",
    reports.filter((r) => r.family),
  );
  // the critics, and a named scholar's grade of each report of the four
  // Sunan as sunnah.com prints it: (:Hadith)-[:GRADED]->(:Critic), as in the store
  batch("UNWIND $rows AS r CREATE (:Critic {id: r.id, name: r.name, work: r.work, grades: r.grades})", meta.critics);
  const gradeTable = rep.grades ? objects(rep.grades) : [];
  batch(
    "UNWIND $rows AS r MATCH (h:Hadith {id: r.h}), (c:Critic {id: r.by}) " +
      "CREATE (h)-[:GRADED {grade: r.grade, class: r.cls}]->(c)",
    reports.flatMap((r) => r.grades.map((k) => ({ h: r.id, by: gradeTable[k].by, grade: gradeTable[k].grade, cls: gradeTable[k].class }))),
  );
  // each route's first transmitter, as recorded by the store's ROOT {route} edges
  const rootRows = reports.flatMap((r) => r.roots.map((n, k) => ({ h: r.id, n: narrators[n].id, route: k })));
  batch("UNWIND $rows AS r MATCH (h:Hadith {id: r.h}), (n:Narrator {id: r.n}) CREATE (h)-[:ROOT {route: r.route}]->(n)", rootRows);
  hops = await getJSON(`${base}/hops.json`);
  hopsLoaded();
  post({ type: "stage", name: "tower", ms: performance.now() - t0 });

  // Stage 3: the aggregated teacher -> student links with evidence.
  const links = await getJSON(`${base}/links.json`);
  progress("links", `Loading ${links.rows.length.toLocaleString("en")} teacher → student links`, 80);
  const L = links.rows.map((r) => ({
    t: narrators[r[0]].id, s: narrators[r[1]].id, v: r[2],
    e: links.evidence[r[3]], c: links.chronology[r[4]], nc: r[5], gap: r[6], ro: !!r[7],
  }));
  batch(
    "UNWIND $rows AS r MATCH (a:Narrator {id: r.t}), (b:Narrator {id: r.s}) " +
      "CREATE (a)-[:TAUGHT {versions: r.v, evidence: r.e, chronology: r.c, n_collections: r.nc, gap_years: r.gap, reconstructed_only: r.ro}]->(b)",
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
// rest of the corpus' 208K hops stay out of memory until needed. Reports are
// tracked one by one, so a report loaded by the gate and then again as part
// of its family is never loaded twice (which would double its hop counts).
async function ensureHops(reportIdxs) {
  if (!hops) await hopsReady;
  const want = new Set(reportIdxs.filter((i) => !loadedReports.has(i)));
  if (!want.size) return 0;
  const rows = [];
  let last = null, pos = 0;
  for (let i = 0; i < hops.length; i += HOP) {
    if (!want.has(hops[i])) continue;
    const key = hops[i] + ":" + hops[i + 1];
    pos = key === last ? pos + 1 : 0;
    last = key;
    const s = hops[i + 3], f = hops[i + 4];
    rows.push({
      h: reports[hops[i]].id, route: hops[i + 1], pos, t: narrators[hops[i + 2]].id,
      s: s < 0 ? "COMPILER:" + COMPILERS[-s - 1] : narrators[s].id, c: s < 0,
      rc: !!(f & 1), kind: f & 2 ? "muallaq" : "heard", inh: !!(f & 4), part: !!(f & 8),
    });
  }
  const props = "{hadith: r.h, route: r.route, pos: r.pos, reconstructed: r.rc, kind: r.kind, inherited: r.inh, partial: r.part}";
  batch(
    "UNWIND [r IN $rows WHERE NOT r.c] AS r MATCH (t:Narrator {id: r.t}), (s:Narrator {id: r.s}) " +
      `CREATE (t)-[:TRANSMITTED ${props}]->(s)`,
    rows,
  );
  batch(
    "UNWIND [r IN $rows WHERE r.c] AS r MATCH (t:Narrator {id: r.t}), (s:Compiler {id: r.s}) " +
      `CREATE (t)-[:TRANSMITTED ${props}]->(s)`,
    rows,
  );
  for (const i of want) loadedReports.add(i);
  return rows.length;
}

self.onmessage = async (e) => {
  const { id, op } = e.data;
  try {
    if (op === "boot") return await boot(e.data.base), post({ id, ok: true });
    if (op === "english") return await ensureEnglish(e.data.base), post({ id, ok: true });
    if (op === "hops") {
      const n = await ensureHops(e.data.reports);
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
