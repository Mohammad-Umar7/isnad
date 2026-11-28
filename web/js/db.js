// Main-thread client for the Relate worker, and the query pack loader.
//
// Every analysis the page shows is a named .cypher file from queries/,
// fetched as text and run unchanged against Relate in the worker. The page
// keeps a log of what ran so the "Cypher" tab can show it.

const inWebDir = location.pathname.includes("/web/");
export const DATA_BASE = new URL("data", location.href.replace(/[^/]*$/, "")).href;
export const QUERY_BASE = new URL(inWebDir ? "../queries" : "queries", location.href.replace(/[^/]*$/, "")).href;

const worker = new Worker(new URL("./relate-worker.js", import.meta.url), { type: "module" });
const pending = new Map();
const listeners = new Set();
export const queryLog = [];
let seq = 0;

worker.onmessage = (e) => {
  const m = e.data;
  if (m.type) {
    for (const fn of listeners) fn(m);
    return;
  }
  const p = pending.get(m.id);
  if (!p) return;
  pending.delete(m.id);
  m.ok ? p.resolve(m.result) : p.reject(new Error(m.error));
};

function call(op, payload = {}) {
  const id = ++seq;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    worker.postMessage({ id, op, ...payload });
  });
}

export const onWorkerEvent = (fn) => listeners.add(fn);
export const boot = () => call("boot", { base: DATA_BASE });
export const loadEnglish = () => call("english", { base: DATA_BASE });
export const loadHops = (reports, key) => call("hops", { reports, key });

export async function cypher(text, params = {}, label = "ad hoc") {
  const t = performance.now();
  const res = await call("query", { cypher: text, params });
  const entry = { label, cypher: text, params, rows: res.rows.length, ms: res.ms, wall: performance.now() - t };
  queryLog.unshift(entry);
  if (queryLog.length > 60) queryLog.pop();
  for (const fn of listeners) fn({ type: "query", entry });
  return res.rows;
}

const queryCache = new Map();
export async function queryText(name) {
  if (!queryCache.has(name)) {
    const res = await fetch(`${QUERY_BASE}/${name}.cypher`);
    if (!res.ok) throw new Error(`query ${name} not found`);
    queryCache.set(name, (await res.text()).trim().replace(/;\s*$/, ""));
  }
  return queryCache.get(name);
}

// Run queries/<name>.cypher with parameters.
export async function query(name, params = {}) {
  return cypher(await queryText(name), params, name);
}

// The query-pack files whose labels and relationships the in-browser graph
// carries (the browser loads hops per report family on demand; grades,
// places and THROUGH stay in the full store used by the CLI and MCP).
export const QUERY_NAMES = [
  "transmission_breadth", "pivot_narrators", "chain_surgery", "trace_routes", "weakest_link",
  "hop_evidence", "chronology_flags", "search_matn_ar", "search_text_en",
];
