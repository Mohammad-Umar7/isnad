// Shared three.js stage: renderer, bloom, orbit camera, HTML labels, and a
// small tween helper for camera flights. Views (galaxy, tower) add their
// objects to a group and register per-frame updates.

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { CSS2DRenderer, CSS2DObject } from "three/addons/renderers/CSS2DRenderer.js";

export { THREE, CSS2DObject };

const canvas = document.getElementById("scene");
export const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;

export const scene = new THREE.Scene();
scene.background = new THREE.Color(0x05070c);
scene.fog = new THREE.FogExp2(0x05070c, 0.0012);

export const camera = new THREE.PerspectiveCamera(55, window.innerWidth / window.innerHeight, 0.5, 6000);
camera.position.set(0, 760, 640);

export const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.dampingFactor = 0.06;
controls.autoRotate = true;
controls.autoRotateSpeed = 0.25;
controls.minDistance = 20;
controls.maxDistance = 1800;

const labelRenderer = new CSS2DRenderer({ element: document.getElementById("labels") });
labelRenderer.setSize(window.innerWidth, window.innerHeight);

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
export const bloom = new UnrealBloomPass(new THREE.Vector2(window.innerWidth, window.innerHeight), 0.72, 0.5, 0.14);
composer.addPass(bloom);
composer.addPass(new OutputPass());

// a faint star field far behind everything, for depth
{
  const n = 2600;
  const pos = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    const r = 1400 + Math.random() * 1600;
    const th = Math.random() * Math.PI * 2;
    const ph = Math.acos(2 * Math.random() - 1);
    pos.set([r * Math.sin(ph) * Math.cos(th), r * Math.cos(ph), r * Math.sin(ph) * Math.sin(th)], i * 3);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  scene.add(new THREE.Points(g, new THREE.PointsMaterial({ color: 0x8090a8, size: 1.4, sizeAttenuation: false, transparent: true, opacity: 0.45 })));
}

const updaters = new Set();
export const onFrame = (fn) => (updaters.add(fn), () => updaters.delete(fn));

// camera flight: move position and orbit target together
let flight = null;
export function flyTo(position, target, ms = 1600) {
  flight = {
    p0: camera.position.clone(), p1: new THREE.Vector3(...position),
    t0: controls.target.clone(), t1: new THREE.Vector3(...target),
    start: performance.now(), ms,
  };
}
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

const clock = new THREE.Clock();
function loop() {
  const dt = Math.min(clock.getDelta(), 0.05);
  const t = clock.elapsedTime;
  if (flight) {
    const k = Math.min(1, (performance.now() - flight.start) / flight.ms);
    const e = ease(k);
    camera.position.lerpVectors(flight.p0, flight.p1, e);
    controls.target.lerpVectors(flight.t0, flight.t1, e);
    if (k >= 1) flight = null;
  }
  for (const fn of updaters) fn(t, dt);
  controls.update();
  composer.render();
  labelRenderer.render(scene, camera);
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);

// Keep the scene centred in the free space between the legend (left) and
// the side panel (right): shift the projection, not the world, so orbiting
// still turns around the target. On narrow screens the camera also stands
// further back, so the whole galaxy or tower fits the free space.
function insets() {
  const w = window.innerWidth, h = window.innerHeight;
  const panel = document.getElementById("panel");
  if (w <= 900) {
    // phone / tablet: the panel is a sheet at the bottom; use the space above it
    const top = panel ? panel.getBoundingClientRect().top : h * 0.5;
    return { left: 0, right: 0, bottom: h - top, free: w, freeH: Math.max(200, top - 110) };
  }
  const legend = document.getElementById("legend");
  const right = panel ? w - panel.getBoundingClientRect().left : 430;
  const lr = legend && !legend.classList.contains("collapsed") ? legend.getBoundingClientRect().right : 0;
  const left = lr > 0 ? lr + 12 : 0;
  return { left, right, bottom: 0, free: Math.max(320, w - left - right), freeH: h - 90 };
}
export function frame() {
  const w = window.innerWidth, h = window.innerHeight;
  const { left, right, bottom } = insets();
  camera.setViewOffset(w, h, Math.round((right - left) / 2), Math.round(bottom / 2 - (w <= 900 ? 30 : 0)), w, h);
  camera.updateProjectionMatrix();
}
// how much further back the camera stands than on a wide screen
export function fitScale() {
  const { free, freeH } = insets();
  const k = window.innerWidth <= 900 ? 860 : 800; // room for the region names around the rim
  return Math.min(3.2, Math.max(1, k / free, 600 / freeH));
}
export const fit = (v) => v.map((x) => x * fitScale());
frame();
camera.position.set(...fit([0, 760, 640]));

window.addEventListener("resize", () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  frame();
  renderer.setSize(window.innerWidth, window.innerHeight);
  composer.setSize(window.innerWidth, window.innerHeight);
  labelRenderer.setSize(window.innerWidth, window.innerHeight);
});

// pointer helpers ------------------------------------------------------
export const pointer = new THREE.Vector2(-10, -10);
export const raycaster = new THREE.Raycaster();
canvas.addEventListener("pointermove", (e) => {
  pointer.x = (e.clientX / window.innerWidth) * 2 - 1;
  pointer.y = -(e.clientY / window.innerHeight) * 2 + 1;
  pointer.clientX = e.clientX;
  pointer.clientY = e.clientY;
});
let downAt = null;
canvas.addEventListener("pointerdown", (e) => (downAt = [e.clientX, e.clientY]));
const clickHandlers = new Set();
export const onClick = (fn) => (clickHandlers.add(fn), () => clickHandlers.delete(fn));
canvas.addEventListener("pointerup", (e) => {
  if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 5) return;
  for (const fn of clickHandlers) fn(e);
});

export function label(text, cls = "node-label") {
  const el = document.createElement("div");
  el.className = cls;
  el.textContent = text;
  return new CSS2DObject(el);
}

// soft round sprite texture for glowing points
export function glowTexture(size = 64) {
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const g = c.getContext("2d");
  const grd = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  grd.addColorStop(0, "rgba(255,255,255,1)");
  grd.addColorStop(0.25, "rgba(255,255,255,0.85)");
  grd.addColorStop(0.6, "rgba(255,255,255,0.18)");
  grd.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = grd;
  g.fillRect(0, 0, size, size);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}
