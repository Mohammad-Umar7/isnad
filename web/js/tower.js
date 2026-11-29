// The chain tower: every route of every version of one report, in 3D.
//
//   each generation is a ring, stacked top (Companions) to bottom
//   ring width       = transmission breadth at that generation; a stage
//                      carried by one narrator collapses onto the axis,
//                      so a gharib report shows a visible neck
//   edges            = recorded hops, coloured by evidence:
//                      gold attested · amber recurrent · slate recorded ·
//                      red when the recorded dates make the hop impossible
//   particles        = transmission flowing down each route
//   six pillars      = the compilers, one per collection
//
// Removing a narrator (chain surgery) recolours the tower from the routes
// that survive; the version counts come from chain_surgery.cypher, run by
// Relate in the worker.

import { THREE, scene, camera, raycaster, pointer, onFrame, onClick, label, glowTexture, flyTo, fit } from "./scene.js";
import { G, rankColor, COLLECTIONS } from "./data.js";
import { cypher, loadHops, query } from "./db.js";

export const tower = new THREE.Group();
scene.add(tower);
tower.visible = false;

const COMPILER_ORDER = ["SB", "SM", "SD", "JT", "SN", "IM"];
const EVIDENCE_COLOR = { attested: 0xe3bd62, recurrent: 0xe7a33d, recorded: 0x7c8698 };
const BAD_CHRONO = new Set(["impossible", "implausible"]);
const glowTex = glowTexture();
const linkIndex = new Map();

let state = null;
const listeners = { hover: () => {}, select: () => {} };
export const onTower = (ev, fn) => (listeners[ev] = fn);

const Y = (g) => 128 - (g - 1) * 21;
const COMPILER_Y = -148;

function linkInfo(t, s) {
  if (!linkIndex.size) for (const l of G.links) linkIndex.set(`${l.t}>${l.s}`, l);
  const a = G.byId.get(t), b = G.byId.get(s);
  if (!a || !b) return null;
  return linkIndex.get(`${a.idx}>${b.idx}`) || null;
}

// --------------------------------------------------------------- data
export async function openFamily(reportsInFamily, title) {
  const ids = reportsInFamily.map((r) => r.id);
  const key = reportsInFamily[0].family || reportsInFamily[0].id;
  await loadHops(reportsInFamily.map((r) => r.idx), key);
  const hops = await cypher(
    "MATCH (t)-[r:TRANSMITTED]->(s) WHERE r.hadith IN $ids " +
      "RETURN t.id AS t, s.id AS s, r.hadith AS h, r.route AS route, r.kind AS kind, " +
      "r.reconstructed AS rc, r.inherited AS inh",
    { ids },
    "tower: transmission subgraph",
  );
  build(reportsInFamily, hops, title);
  return { hops: hops.length };
}

function routesOf(hops, reportIds) {
  // Each route id is one complete recorded route (shared trunk included), so
  // a route is just its hops followed from the narrator nobody precedes.
  const keep = new Set(reportIds);
  const groups = new Map();
  for (const h of hops) {
    if (!keep.has(h.h)) continue;
    const key = `${h.h}#${h.route}`;
    if (!groups.has(key)) groups.set(key, { report: h.h, next: new Map(), targets: new Set() });
    const g = groups.get(key);
    g.next.set(h.t, h.s);
    g.targets.add(h.s);
  }
  const routes = [];
  for (const g of groups.values()) {
    let n = [...g.next.keys()].find((x) => !g.targets.has(x));
    const nodes = [];
    while (n && !nodes.includes(n)) {
      nodes.push(n);
      if (n.startsWith("COMPILER:")) break;
      n = g.next.get(n);
    }
    if (nodes.length && nodes[nodes.length - 1].startsWith("COMPILER:")) routes.push({ report: g.report, nodes });
  }
  return routes;
}

// ------------------------------------------------------------- layout
function layout(nodeIds, hops) {
  const gen = new Map();
  for (const id of nodeIds) {
    if (id.startsWith("COMPILER:")) continue;
    const g = G.byId.get(id)?.gen;
    if (g) gen.set(id, g);
  }
  // fill missing generations from neighbours
  for (let pass = 0; pass < 3; pass++) {
    for (const h of hops) {
      if (h.s.startsWith("COMPILER:")) continue;
      if (!gen.has(h.s) && gen.has(h.t)) gen.set(h.s, gen.get(h.t) + 1);
      if (!gen.has(h.t) && gen.has(h.s)) gen.set(h.t, Math.max(1, gen.get(h.s) - 1));
    }
  }
  for (const id of nodeIds) if (!id.startsWith("COMPILER:") && !gen.has(id)) gen.set(id, 6);

  const layers = new Map();
  for (const [id, g] of gen) {
    if (!layers.has(g)) layers.set(g, []);
    layers.get(g).push(id);
  }
  const parents = new Map();
  for (const h of hops) {
    if (!parents.has(h.s)) parents.set(h.s, new Set());
    parents.get(h.s).add(h.t);
  }
  const angle = new Map();
  const pos = new Map();
  const gens = [...layers.keys()].sort((a, b) => a - b);
  for (const g of gens) {
    const ids = layers.get(g);
    // barycentre ordering: sit under your teachers
    const want = ids.map((id) => {
      const ps = [...(parents.get(id) || [])].filter((p) => angle.has(p));
      if (!ps.length) return [id, Math.random() * Math.PI * 2];
      let x = 0, z = 0;
      for (const p of ps) { x += Math.cos(angle.get(p)); z += Math.sin(angle.get(p)); }
      return [id, Math.atan2(z, x)];
    });
    want.sort((a, b) => a[1] - b[1]);
    const k = ids.length;
    const r = k === 1 ? 0 : Math.min(78, 9 + k * 4.4);
    const offset = want.length ? want[0][1] : 0;
    want.forEach(([id], i) => {
      const a = offset + (i / k) * Math.PI * 2;
      angle.set(id, k === 1 ? (angle.get([...(parents.get(id) || [])][0]) ?? 0) : a);
      pos.set(id, new THREE.Vector3(Math.cos(a) * r, Y(g), Math.sin(a) * r));
    });
  }
  COMPILER_ORDER.forEach((c, i) => {
    const a = (i / 6) * Math.PI * 2 + Math.PI / 6;
    pos.set("COMPILER:" + c, new THREE.Vector3(Math.cos(a) * 70, COMPILER_Y, Math.sin(a) * 70));
  });
  return { pos, gen, layers, gens };
}

// -------------------------------------------------------------- build
function clear() {
  tower.traverse((o) => {
    if (o.geometry) o.geometry.dispose();
    if (o.material && o.material.dispose) o.material.dispose();
    if (o.element) o.element.remove();
  });
  tower.clear();
}

function build(reports, hops, title) {
  clear();
  const reportIds = reports.map((r) => r.id);
  const nodeIds = new Set();
  for (const h of hops) { nodeIds.add(h.t); nodeIds.add(h.s); }
  const { pos, gen, layers, gens } = layout(nodeIds, hops);
  const routes = routesOf(hops, reportIds);

  // how many versions pass through each narrator (for size), pivots
  const through = new Map();
  for (const r of routes) for (const n of new Set(r.nodes)) {
    if (!through.has(n)) through.set(n, new Set());
    through.get(n).add(r.report);
  }
  const withRoutes = new Set(routes.map((r) => r.report)).size || 1;
  const pivots = new Set([...through].filter(([n, s]) => !n.startsWith("COMPILER:") && s.size === withRoutes).map(([n]) => n));

  // generation guides
  const guideMat = new THREE.LineBasicMaterial({ color: 0xd9b45a, transparent: true, opacity: 0.12 });
  // name the era once, at its first generation in this tower (Ibn Hajar's
  // bands: 1 Companions, 2-6 Successors, 7-9 their students, 10-12 the
  // compilers' teachers); the counts live in the panel's chart
  const era = (g) => (g === 1 ? "Companions" : g <= 6 ? "Successors" : g <= 9 ? "their students" : "compilers' teachers");
  const named = new Set();
  for (const g of gens) {
    const k = layers.get(g).length;
    const r = k === 1 ? 6 : Math.min(78, 9 + k * 4.4);
    const pts = [];
    for (let i = 0; i <= 96; i++) pts.push(new THREE.Vector3(Math.cos((i / 96) * Math.PI * 2) * r, Y(g), Math.sin((i / 96) * Math.PI * 2) * r));
    tower.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), guideMat));
    // generation labels hang off the left of each ring (right-aligned) and
    // narrator names off the right of each node, so the two never collide
    const e = g ? era(g) : null;
    const l = label(`gen ${g ?? "?"}${e && !named.has(e) ? ` · ${e}` : ""}`, "node-label ring");
    if (e) named.add(e);
    l.position.set(-(r + 10), Y(g), 0);
    l.center.set(1, 0.5);
    tower.add(l);
  }

  // nodes
  const nodes = new Map();
  const sphere = new THREE.SphereGeometry(1, 24, 16);
  for (const id of nodeIds) {
    const p = pos.get(id);
    const isC = id.startsWith("COMPILER:");
    const n = isC ? null : G.byId.get(id);
    const v = through.get(id)?.size || 1;
    const color = new THREE.Color(isC ? 0xf3d98e : rankColor(n?.rank));
    const group = new THREE.Group();
    group.position.copy(p);
    let mesh;
    if (isC) {
      mesh = new THREE.Mesh(new THREE.CylinderGeometry(3.2, 4.2, 16, 24),
        new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.9 }));
      const l = label(COLLECTIONS[id.split(":")[1]], "node-label compiler");
      l.position.set(0, -14, 0);
      group.add(l);
    } else {
      const s = 1.5 + Math.sqrt(v) * 0.75;
      mesh = new THREE.Mesh(sphere, new THREE.MeshBasicMaterial({ color }));
      mesh.scale.setScalar(s);
      if (pivots.has(id) || layers.get(gen.get(id))?.length === 1) {
        const l = label(n?.name || id, "node-label pivot");
        l.center.set(0, 0.5); // left edge at the node; CSS padding clears the sphere
        // names are clickable too: easier than hitting a small sphere
        l.element.style.pointerEvents = "auto";
        l.element.style.cursor = "pointer";
        l.element.addEventListener("click", () =>
          listeners.select(G.byId.get(id), { through: throughCount(id), total: state.reportIds.length }));
        group.add(l);
      }
      if (pivots.has(id)) {
        const ring = new THREE.Mesh(new THREE.TorusGeometry(s + 2.6, 0.22, 8, 48),
          new THREE.MeshBasicMaterial({ color: 0xf3d98e, transparent: true, opacity: 0.85 }));
        ring.rotation.x = Math.PI / 2;
        group.add(ring);
      }
    }
    mesh.userData.id = id;
    // a larger invisible sphere makes nodes easy to hover and click
    const hit = new THREE.Mesh(sphere, new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false }));
    hit.scale.setScalar(isC ? 9 : Math.max(5, mesh.scale.x * 2.2));
    hit.userData.id = id;
    group.add(hit);
    const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color, transparent: true, opacity: 0.55, blending: THREE.AdditiveBlending, depthWrite: false }));
    halo.scale.setScalar(isC ? 18 : 6 + Math.sqrt(v) * 2.2);
    group.add(mesh, halo);
    tower.add(group);
    nodes.set(id, { id, group, mesh, hit, halo, base: mesh.scale.x, color, pivot: pivots.has(id) });
  }

  // edges: one curve per distinct teacher -> student pair
  const pairs = new Map();
  for (const h of hops) {
    const k = `${h.t}>${h.s}`;
    if (!pairs.has(k)) pairs.set(k, { t: h.t, s: h.s, reports: new Set(), stated: false, muallaq: true });
    const p = pairs.get(k);
    p.reports.add(h.h);
    // a pair is "stated" if any hop is two names side by side in a chain's
    // text; it is mu'allaq only if every hop is a citation without a chain
    if (!h.rc && !h.inh) p.stated = true;
    if (h.kind !== "muallaq") p.muallaq = false;
  }
  const edges = [];
  for (const e of pairs.values()) {
    const a = pos.get(e.t), b = pos.get(e.s);
    const mid = a.clone().lerp(b, 0.5);
    const out = new THREE.Vector3(mid.x, 0, mid.z);
    const bulge = out.length() < 1 ? new THREE.Vector3(0, 0, 0) : out.normalize().multiplyScalar(6);
    const curve = new THREE.CubicBezierCurve3(a, a.clone().lerp(b, 0.33).add(bulge), a.clone().lerp(b, 0.66).add(bulge), b);
    const info = e.s.startsWith("COMPILER:") ? null : linkInfo(e.t, e.s);
    const bad = info && BAD_CHRONO.has(info.chronology);
    const color = new THREE.Color(bad ? 0xff4d5a : EVIDENCE_COLOR[info?.evidence || "recorded"] ?? 0xe3bd62);
    if (e.s.startsWith("COMPILER:")) color.set(0xcfb072);
    if (e.muallaq) color.set(0x9a8fd0);
    else if (!e.stated) color.set(0x8fa3c7);
    const faint = e.muallaq || !e.stated;
    const w = (faint ? 0.16 : 0.22) + Math.min(1.1, e.reports.size * 0.09) * (faint ? 0.5 : 1);
    const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, 40, w, 6, false),
      new THREE.MeshBasicMaterial({ color, transparent: true, opacity: faint ? 0.3 : 0.5, blending: THREE.AdditiveBlending, depthWrite: false }));
    tower.add(tube);
    edges.push({ ...e, curve, tube, color, info, alive: true });
  }

  // The source of a report the source data marks as the Prophet's words
  // (marfu', qudsi): a quiet light above the Companions, joined only to the
  // Companions whose routes carry such a report. Nothing is drawn for a
  // Companion's or a later figure's own words, nor for a route that stops
  // short of a Companion.
  const types = new Map(reports.map((r) => [r.id, r.type]));
  const toProphet = new Set(routes
    .filter((r) => ["marfu", "qudsi", "mixed"].includes(types.get(r.report)) && gen.get(r.nodes[0]) === 1)
    .map((r) => r.nodes[0]));
  if (toProphet.size) {
    const top = new THREE.Vector3(0, Y(0) + 8, 0);
    const orb = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color: 0xfff1c4, transparent: true, opacity: 0.9, blending: THREE.AdditiveBlending, depthWrite: false }));
    orb.scale.setScalar(16);
    orb.position.copy(top);
    tower.add(orb);
    const l = label("the Prophet ﷺ", "node-label prophet");
    l.element.innerHTML = 'the Prophet <span class="saw">ﷺ</span>';
    l.position.copy(top).add(new THREE.Vector3(0, 9, 0));
    tower.add(l);
    const mat = new THREE.LineDashedMaterial({ color: 0xf3d98e, transparent: true, opacity: 0.45, dashSize: 2, gapSize: 2 });
    for (const id of toProphet) {
      const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints([top, pos.get(id)]), mat);
      line.computeLineDistances();
      tower.add(line);
    }
  }

  // particles flowing down every edge
  const pCount = edges.reduce((s, e) => s + Math.min(5, 1 + e.reports.size), 0);
  const pMesh = new THREE.InstancedMesh(new THREE.SphereGeometry(0.55, 8, 6),
    new THREE.MeshBasicMaterial({ color: 0xfff1c4, transparent: true, opacity: 0.8, blending: THREE.AdditiveBlending, depthWrite: false }), pCount);
  const particles = [];
  edges.forEach((e, ei) => {
    for (let k = 0; k < Math.min(5, 1 + e.reports.size); k++) particles.push({ e: ei, phase: Math.random(), speed: 0.12 + Math.random() * 0.08 });
  });
  tower.add(pMesh);

  state = { reports, reportIds, hops, routes, nodes, edges, particles, pMesh, pos, pivots, removed: null, title, gens, layers };
  restore();
  tower.visible = true;
  flyTo(fit([0, 30, 430]), [0, -10, 0], 1700);
}

// ------------------------------------------------------------ animate
const m4 = new THREE.Matrix4();
const hidden = new THREE.Matrix4().makeScale(0, 0, 0);
onFrame((t, dt) => {
  if (!tower.visible || !state) return;
  const { particles, edges, pMesh } = state;
  particles.forEach((p, i) => {
    const e = edges[p.e];
    if (!e.alive) { pMesh.setMatrixAt(i, hidden); return; }
    p.phase = (p.phase + dt * p.speed) % 1;
    const v = e.curve.getPoint(p.phase);
    m4.makeTranslation(v.x, v.y, v.z);
    pMesh.setMatrixAt(i, m4);
  });
  pMesh.instanceMatrix.needsUpdate = true;
  for (const n of state.nodes.values()) {
    if (n.pivot && !state.removed) n.halo.material.opacity = 0.45 + 0.25 * Math.sin(t * 2.2);
  }
  hover();
});

function pickNode() {
  raycaster.setFromCamera(pointer, camera);
  const meshes = [...state.nodes.values()].map((n) => n.hit);
  const hit = raycaster.intersectObjects(meshes, false)[0];
  return hit ? hit.object.userData.id : null;
}
let lastHover = null;
function hover() {
  const id = pickNode();
  if (id !== lastHover) {
    lastHover = id;
    listeners.hover(id ? { id, narrator: G.byId.get(id), through: throughCount(id) } : null);
  }
}
function throughCount(id) {
  return new Set(state.routes.filter((r) => r.nodes.includes(id)).map((r) => r.report)).size;
}
onClick(() => {
  if (!tower.visible || !state) return;
  const id = pickNode();
  if (id && !id.startsWith("COMPILER:")) listeners.select(G.byId.get(id), { through: throughCount(id), total: state.reportIds.length });
});

// ------------------------------------------------------------- surgery
export async function remove(id) {
  if (!state) return null;
  state.removed = id;
  const alive = state.routes.filter((r) => !r.nodes.includes(id));
  const aliveEdge = new Set();
  const aliveNode = new Set();
  for (const r of alive) {
    for (let i = 0; i < r.nodes.length - 1; i++) aliveEdge.add(`${r.nodes[i]}>${r.nodes[i + 1]}`);
    for (const n of r.nodes) aliveNode.add(n);
  }
  for (const e of state.edges) {
    e.alive = aliveEdge.has(`${e.t}>${e.s}`);
    e.tube.material.color.set(e.alive ? e.color : 0x5a1a22);
    e.tube.material.opacity = e.alive ? 0.72 : 0.16;
  }
  for (const n of state.nodes.values()) {
    const on = aliveNode.has(n.id);
    if (n.id === id) {
      n.mesh.material.color.set(0xff3344);
      n.halo.material.color.set(0xff3344);
      n.halo.material.opacity = 0.9;
      n.mesh.scale.setScalar(n.base * 1.25);
    } else {
      n.mesh.material.color.copy(on ? n.color : new THREE.Color(0x3a2328));
      n.halo.material.opacity = on ? 0.55 : 0.08;
    }
  }
  // the numbers come from Relate: chain_surgery.cypher in the worker
  const family = state.reports[0].family;
  let rows;
  if (family) rows = await query("chain_surgery", { family, remove: id });
  else rows = state.reports.map((r) => ({ id: r.id, survives: alive.some((x) => x.report === r.id) }));
  const surviving = rows.filter((r) => r.survives).length;
  return { surviving, total: rows.length, rows, jsSurviving: new Set(alive.map((r) => r.report)).size };
}

export function restore() {
  if (!state) return;
  state.removed = null;
  for (const e of state.edges) {
    e.alive = true;
    e.tube.material.color.copy(e.color);
    e.tube.material.opacity = 0.5;
  }
  for (const n of state.nodes.values()) {
    n.mesh.material.color.copy(n.color);
    n.halo.material.color.copy(n.color);
    n.halo.material.opacity = 0.55;
    n.mesh.scale.setScalar(n.base);
  }
}

export const currentTower = () => state;

export function showTower(on) {
  tower.visible = on && !!state;
  if (on && state) flyTo(fit([0, 30, 430]), [0, -10, 0], 1500);
}
