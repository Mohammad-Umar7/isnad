// The narrator galaxy: all 6,786 narrators at once.
//
//   distance from the centre = generation (Companions at the core, the
//                              compilers' teachers on the rim)
//   angle                    = region of the narrator's recorded residence,
//                              west (Egypt) to east (Khurasan)
//   size and brightness      = how many reports pass through the narrator
//   colour                   = region
//
// Read outward and you watch transmission leave the Hijaz for Iraq, al-Sham
// and finally Khurasan and Transoxiana over two and a half centuries.

import { THREE, scene, camera, raycaster, pointer, onFrame, onClick, label, glowTexture, flyTo } from "./scene.js";
import { G, REGIONS, SECTORS } from "./data.js";

export const galaxy = new THREE.Group();
let points, linkLines, selLines;
let positions;
const listeners = { hover: () => {}, select: () => {} };
export const onGalaxy = (ev, fn) => (listeners[ev] = fn);

const GEN_R = (g) => (g && g > 0 ? 34 + g * 30 : 420);

function hash(s) {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return ((h >>> 0) % 100000) / 100000;
}

function place(n) {
  const r0 = GEN_R(n.gen);
  const jr = (hash(n.id + "r") - 0.5) * 16;
  let theta;
  if (n.region === "unknown") {
    theta = hash(n.id) * Math.PI * 2;
  } else {
    const sector = SECTORS.indexOf(n.region);
    const width = (Math.PI * 2) / SECTORS.length;
    // spread inside the sector by the city's longitude so cities cluster
    const lon = n.cityObj ? n.cityObj.lon : 40;
    const t = ((lon + 10) % 30) / 30;
    theta = sector * width + width * (0.12 + 0.76 * (0.55 * t + 0.45 * hash(n.id)));
  }
  const y = (hash(n.id + "y") - 0.5) * (10 + (n.gen || 12) * 1.6) - (n.gen || 12) * 3;
  return [Math.cos(theta) * (r0 + jr), y, Math.sin(theta) * (r0 + jr)];
}

const vert = `
  attribute float size; attribute vec3 color; attribute float glow;
  varying vec3 vColor; varying float vGlow; uniform float uTime; uniform float uDim;
  void main() {
    vColor = color; vGlow = glow;
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    float tw = 0.85 + 0.15 * sin(uTime * 1.7 + position.x * 0.07 + position.z * 0.05);
    gl_PointSize = size * tw * (520.0 / -mv.z);
    gl_Position = projectionMatrix * mv;
  }`;
const frag = `
  uniform sampler2D uTex; uniform float uDim;
  varying vec3 vColor; varying float vGlow;
  void main() {
    vec4 t = texture2D(uTex, gl_PointCoord);
    float a = t.a * mix(uDim, 1.0, vGlow);
    gl_FragColor = vec4(vColor * (0.5 + 0.75 * vGlow), a * 0.9);
  }`;

export function buildGalaxy() {
  const N = G.narrators.length;
  positions = new Float32Array(N * 3);
  const colors = new Float32Array(N * 3);
  const sizes = new Float32Array(N);
  const glow = new Float32Array(N);
  const c = new THREE.Color();
  G.narrators.forEach((n, i) => {
    const p = place(n);
    positions.set(p, i * 3);
    c.set(REGIONS[n.region].color);
    colors.set([c.r, c.g, c.b], i * 3);
    const v = n.versions || 0;
    sizes[i] = Math.min(15, 3.0 + Math.log2(1 + v) * 1.55);
    glow[i] = Math.min(0.85, 0.16 + Math.log10(1 + v) / 3.6) * (n.region === "unknown" ? 0.55 : 1);
  });
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geo.setAttribute("color", new THREE.BufferAttribute(colors, 3));
  geo.setAttribute("size", new THREE.BufferAttribute(sizes, 1));
  geo.setAttribute("glow", new THREE.BufferAttribute(glow, 1));
  const mat = new THREE.ShaderMaterial({
    vertexShader: vert, fragmentShader: frag, transparent: true, depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: { uTex: { value: glowTexture() }, uTime: { value: 0 }, uDim: { value: 0.55 } },
  });
  points = new THREE.Points(geo, mat);
  galaxy.add(points);

  // teacher -> student threads (links carried by 3+ reports), faint
  const L = G.links.filter((l) => l.versions >= 4);
  const lp = new Float32Array(L.length * 6);
  const lc = new Float32Array(L.length * 6);
  const ca = new THREE.Color(), cb = new THREE.Color();
  L.forEach((l, i) => {
    lp.set(positions.subarray(l.t * 3, l.t * 3 + 3), i * 6);
    lp.set(positions.subarray(l.s * 3, l.s * 3 + 3), i * 6 + 3);
    ca.set(REGIONS[G.narrators[l.t].region].color);
    cb.set(REGIONS[G.narrators[l.s].region].color);
    lc.set([ca.r, ca.g, ca.b, cb.r, cb.g, cb.b], i * 6);
  });
  const lg = new THREE.BufferGeometry();
  lg.setAttribute("position", new THREE.BufferAttribute(lp, 3));
  lg.setAttribute("color", new THREE.BufferAttribute(lc, 3));
  linkLines = new THREE.LineSegments(lg, new THREE.LineBasicMaterial({
    vertexColors: true, transparent: true, opacity: 0.04, blending: THREE.AdditiveBlending, depthWrite: false,
  }));
  galaxy.add(linkLines);

  // generation rings and their labels
  const ringMat = new THREE.LineBasicMaterial({ color: 0xd9b45a, transparent: true, opacity: 0.09 });
  const names = { 1: "Companions", 3: "Successors", 6: "Successors' successors", 9: "Later transmitters", 11: "Compilers' teachers" };
  for (let g = 1; g <= 12; g++) {
    const r = GEN_R(g);
    const pts = [];
    for (let k = 0; k <= 128; k++) pts.push(new THREE.Vector3(Math.cos((k / 128) * Math.PI * 2) * r, -g * 3, Math.sin((k / 128) * Math.PI * 2) * r));
    galaxy.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), ringMat));
    if (names[g]) {
      // fan the ring names out along a diagonal so they never stack
      const a = Math.PI * 0.7;
      const l = label(`${g} · ${names[g]}`, "node-label ring");
      l.position.set(Math.cos(a) * (r + 4), -g * 3 + 2, Math.sin(a) * (r + 4));
      galaxy.add(l);
    }
  }
  // region names around the rim
  SECTORS.forEach((key, i) => {
    const w = (Math.PI * 2) / SECTORS.length;
    const th = i * w + w / 2;
    const l = label(REGIONS[key].name, "node-label ring");
    l.position.set(Math.cos(th) * 470, -30, Math.sin(th) * 470);
    galaxy.add(l);
  });

  selLines = new THREE.Group();
  galaxy.add(selLines);
  scene.add(galaxy);

  onFrame((t) => {
    if (!galaxy.visible) return;
    mat.uniforms.uTime.value = t;
    hover();
  });
  onClick(() => {
    if (!galaxy.visible) return;
    const i = pick();
    if (i != null) select(i);
  });
}

function pick() {
  raycaster.setFromCamera(pointer, camera);
  raycaster.params.Points.threshold = Math.max(2.5, camera.position.length() / 160);
  const hits = raycaster.intersectObject(points);
  if (!hits.length) return null;
  // prefer the most prolific narrator among the close hits
  hits.sort((a, b) => a.distanceToRay - b.distanceToRay);
  const close = hits.filter((h) => h.distanceToRay < hits[0].distanceToRay * 1.6).slice(0, 6);
  close.sort((a, b) => (G.narrators[b.index].versions || 0) - (G.narrators[a.index].versions || 0));
  return close[0].index;
}

let lastHover = null;
function hover() {
  const i = pick();
  if (i !== lastHover) {
    lastHover = i;
    listeners.hover(i == null ? null : G.narrators[i]);
  }
}

export function select(i) {
  const n = G.narrators[i];
  selLines.clear();
  const mk = (pairs, color) => {
    const arr = new Float32Array(pairs.length * 6);
    pairs.forEach(([a, b], k) => {
      arr.set(positions.subarray(a * 3, a * 3 + 3), k * 6);
      arr.set(positions.subarray(b * 3, b * 3 + 3), k * 6 + 3);
    });
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(arr, 3));
    selLines.add(new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending })));
  };
  const teachers = G.links.filter((l) => l.s === i).map((l) => [l.t, l.s]);
  const students = G.links.filter((l) => l.t === i).map((l) => [l.t, l.s]);
  mk(teachers, 0xf3d98e);
  mk(students, 0x3ccf9a);
  const p = positions.subarray(i * 3, i * 3 + 3);
  flyTo([p[0] * 1.25 + 40, p[1] + 90, p[2] * 1.25 + 40], [p[0], p[1], p[2]], 1400);
  listeners.select(n, { teachers: teachers.length, students: students.length });
}

export function clearSelection() {
  if (selLines) selLines.clear();
}

export function showGalaxy(on) {
  galaxy.visible = on;
  if (on) flyTo([0, 760, 640], [0, -30, 0], 1800);
}
