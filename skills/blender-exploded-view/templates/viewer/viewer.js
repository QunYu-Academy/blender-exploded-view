// 3D 爆炸图展示页：读 model.glb（每个零件一个节点，节点名 = 零件 id）和 parts.json（名称、规格、爆炸方向）。
// 三种看法：装好 / 爆炸（滑块控制拆开多少）/ 零件（单独看一个，其他隐藏或半透明）。网页里不写死任何坐标，全部来自这两个文件。
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { DRACOLoader } from "three/addons/loaders/DRACOLoader.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

const $ = (s) => document.querySelector(s);
const canvas = $("#c");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
renderer.setClearColor(0x000000, 0);          // 透明：露出页面的渐变底色
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;

const scene = new THREE.Scene();
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.03).texture;
scene.environmentIntensity = 0.9;
const camera = new THREE.PerspectiveCamera(32, 1, 0.001, 100);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.autoRotateSpeed = 1.2;
const key = new THREE.DirectionalLight(0xffffff, 2.2);
key.castShadow = true;
key.shadow.mapSize.set(2048, 2048);
key.shadow.bias = -0.0002;
key.shadow.normalBias = 0.01;
scene.add(key, key.target, new THREE.HemisphereLight(0xffffff, 0x8a8f99, 0.35));
const ground = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShadowMaterial({ opacity: 0.18 }));
ground.rotation.x = -Math.PI / 2;
ground.receiveShadow = true;
scene.add(ground);

const state = { t: 0, target: 0, mode: "assembled", sel: null, ghost: false, numbers: false, info: null };
const P = {};            // id → { node, home, ex, meta, meshes, rank }
let ORDER = [], SIZE = 1, CENTER = new THREE.Vector3(), FLOOR = 0;

// 画面里没被面板挡住的那块（桌面：左边零件表和右边卡片之间；手机：标题和底部工具条之间），模型放在它的正中
function freeRect() {
  const W = canvas.clientWidth, H = canvas.clientHeight, r = (s) => document.querySelector(s)?.getBoundingClientRect();
  const phone = W <= 760;
  let x0 = 0, x1 = W, y0 = 0, y1 = H;
  const top = r(".top"), dock = r(".dock"), panel = r("#panel"), card = !$("#card").hidden && r("#card");
  if (phone) {
    y0 = top ? top.bottom + 8 : 0;
    y1 = Math.min(dock ? dock.top - 8 : H, card ? card.top - 8 : H);
  } else {
    x0 = panel ? panel.right + 12 : 0;
    x1 = card ? card.left - 12 : W;
    y0 = top ? top.bottom : 0;
    y1 = dock ? dock.top - 8 : H;
  }
  return { W, H, x0, x1, y0, y1, w: Math.max(x1 - x0, W * 0.3), h: Math.max(y1 - y0, H * 0.3) };
}
function resize() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  const f = freeRect();
  camera.setViewOffset(w, h, w / 2 - (f.x0 + f.x1) / 2, h / 2 - (f.y0 + f.y1) / 2, w, h);
  camera.updateProjectionMatrix();
}
addEventListener("resize", resize);

// ---------------- 读模型 ----------------
const bar = $("#loading i");
const info = await (await fetch("parts.json")).json();
state.info = info;
let finishStudio, createRig, rig;
if (info.studioLight) {
  try {
    const studio = await import("./studio.js");
    const response = await fetch("./studio-light.exr");
    if (!response.ok) throw Error(response.statusText);
    studio.lightStudio(scene, pmrem, await response.arrayBuffer());
    finishStudio = studio.finishStudio;
    createRig = (await import("./rig.js")).studioRig;
  } catch (e) {
    console.warn("Using neutral lighting", e);
  }
}
pmrem.dispose();
const loader = new GLTFLoader();
const draco = new DRACOLoader();
draco.setDecoderPath(new URL("libs/draco/", import.meta.resolve("three/addons/")).href);
loader.setDRACOLoader(draco);
const gltf = await new Promise((ok, fail) => loader.load("model.glb", ok, (e) => { if (e.total) bar.style.width = (100 * e.loaded / e.total) + "%"; }, fail));
const root = gltf.scene;
scene.add(root);
const metaById = Object.fromEntries(info.parts.map((m) => [m.id, m]));
root.traverse((o) => {
  if (o.isMesh) {
    o.castShadow = o.receiveShadow = true;
    o.material = o.material.clone();          // 每个零件自己一份材质，高亮、半透明互不影响
    finishStudio?.(o.material, info.materials?.[o.material.name]?.finish);
    o.material.userData.base = { opacity: o.material.opacity, transparent: o.material.transparent, emissive: o.material.emissive?.clone() };
  }
});
for (const m of info.parts) {
  const node = root.getObjectByName(m.id);
  if (!node) { console.warn("模型里没有零件", m.id); continue; }
  const meshes = [];
  node.traverse((o) => { if (o.isMesh) { o.userData.pid = m.id; meshes.push(o); } });
  P[m.id] = { node, home: node.position.clone(), ex: new THREE.Vector3(...m.explode).multiplyScalar(0.001), meta: m, meshes };
}
// 拆开的先后：order 小的先走，同一 order 按离中心远近
ORDER = info.parts.filter((m) => P[m.id]);
const gi = {};                                   // 零件表按组归拢（组按第一次出现的先后），组内保持原来的顺序
ORDER.forEach((m) => { if (!(m.group in gi)) gi[m.group] = Object.keys(gi).length; });
ORDER = ORDER.map((m, i) => [m, i]).sort((a, b) => (gi[a[0].group] - gi[b[0].group]) || (a[1] - b[1])).map(([m]) => m);
const byStart = [...ORDER].sort((a, b) => (a.order - b.order) || (P[b.id].ex.length() - P[a.id].ex.length()));
byStart.forEach((m, i) => (P[m.id].rank = byStart.length > 1 ? i / (byStart.length - 1) : 0));
const box = new THREE.Box3().setFromObject(root);
box.getCenter(CENTER);
SIZE = box.getSize(new THREE.Vector3()).length();
FLOOR = box.min.y;

// ---------------- 列表和卡片 ----------------
const groups = info.groups || {};
const list = $("#list");
$("#count").textContent = ORDER.length;
$("#meta").textContent = [info.size_mm && `${info.size_mm.join(" × ")} mm`, `${ORDER.length} 个零件`, info.summary].filter(Boolean).join(" · ");
let lastGroup = null;
ORDER.forEach((m, i) => {
  if (m.group && m.group !== lastGroup) {
    const g = document.createElement("li");
    g.className = "grp";
    g.textContent = groups[m.group] || m.group;
    list.append(g);
    lastGroup = m.group;
  }
  const li = document.createElement("li");
  li.dataset.id = m.id;
  li.innerHTML = `<span class="n">${i + 1}</span><span class="nm"></span>${m.qty > 1 ? `<span class="q">×${m.qty}</span>` : ""}`;
  li.querySelector(".nm").textContent = m.name;
  li.onclick = () => select(m.id, true);
  list.append(li);
});
$("#search").oninput = (e) => {
  const q = e.target.value.trim().toLowerCase();
  list.querySelectorAll("li[data-id]").forEach((li) => (li.hidden = q && !metaById[li.dataset.id].name.toLowerCase().includes(q)));
};
$("#panelToggle").onclick = () => { $("#panel").classList.toggle("min"); setTimeout(resize, 320); };
if (innerWidth <= 760) $("#panel").classList.add("min");      // 手机：零件表先收起来，把地方留给模型

const fmt = (v) => (Math.round(v * 10) / 10).toString();
function showCard(id) {
  const card = $("#card");
  if (!id) { card.hidden = true; return; }
  const m = metaById[id], i = ORDER.findIndex((x) => x.id === id);
  $("#cardIndex").textContent = `${i + 1} / ${ORDER.length}`;
  $("#cardName").textContent = m.name;
  $("#cardDesc").textContent = m.desc || "";
  const rows = [["外形尺寸", `${m.size.map(fmt).join(" × ")} mm`], ...(m.qty > 1 ? [["数量", m.qty]] : []), ...(m.material ? [["材质", (info.materials?.[m.material]?.label) || m.material]] : []),
    ...Object.entries(m.specs || {})];
  const dl = $("#cardSpecs");
  dl.replaceChildren(...rows.flatMap(([k, v]) => { const a = document.createElement("dt"), b = document.createElement("dd"); a.textContent = k; b.textContent = v; return [a, b]; }));
  card.hidden = false;
}
$("#prev").onclick = () => step(-1);
$("#next").onclick = () => step(1);
$("#cardClose").onclick = () => select(null);
function step(d) {
  const i = ORDER.findIndex((x) => x.id === state.sel);
  select(ORDER[(i + d + ORDER.length) % ORDER.length].id, true);
}

// ---------------- 高亮 / 半透明 ----------------
const HI = new THREE.Color(0x2f6bff);
function paint() {
  for (const [id, p] of Object.entries(P)) {
    const on = id === state.sel, hover = id === hoverId;
    const dim = state.sel && !on && state.ghost;                          // 透视打开：其他零件半透明
    const hide = state.mode === "part" && state.sel && !on && !state.ghost;  // 零件模式：默认只留选中的那个
    p.node.visible = !hide;
    for (const o of p.meshes) {
      const b = o.material.userData.base;
      o.material.transparent = dim || b.transparent;
      o.material.opacity = dim ? 0.12 : b.opacity;
      o.material.depthWrite = !dim;
      o.castShadow = !dim;
      const glow = state.mode === "part" ? (hover && !on ? 0.06 : 0) : on ? 0.16 : hover ? 0.08 : 0;   // 只是淡淡一层，零件本来的颜色要看得出来
      if (o.material.emissive) o.material.emissive.copy(glow ? HI.clone().multiplyScalar(glow) : b.emissive || new THREE.Color(0));
    }
  }
  list.querySelectorAll("li[data-id]").forEach((li) => li.classList.toggle("on", li.dataset.id === state.sel));
  document.querySelectorAll(".tag").forEach((t) => t.classList.toggle("on", t.dataset.id === state.sel));
}

function select(id, focus = false) {
  state.sel = id;
  showCard(id);
  resize();
  if (!id && state.mode === "part") setMode("assembled");
  paint();
  if (id) {
    const li = list.querySelector(`li[data-id="${CSS.escape(id)}"]`);   // 只滚零件表自己，不用 scrollIntoView（手机上会把整页推上去）
    if (li && (li.offsetTop < list.scrollTop || li.offsetTop + li.offsetHeight > list.scrollTop + list.clientHeight)) list.scrollTop = li.offsetTop - list.clientHeight / 2;
    if (focus || state.mode === "part") frame(partBox(id), state.mode === "part" ? 1.9 : 2.6);
  }
  history.replaceState(null, "", id ? `#part=${encodeURIComponent(id)}` : location.pathname + location.search);
}

function partBox(id) {
  const b = new THREE.Box3();
  for (const o of P[id].meshes) b.expandByObject(o);
  return b;
}

// ---------------- 镜头 ----------------
let tween = null;
function frame(b, pad = 1.25, dir = null) {
  const c = b.getCenter(new THREE.Vector3()), r = Math.max(b.getSize(new THREE.Vector3()).length() / 2, SIZE * 0.02);
  const d = dir ? dir.clone().normalize() : camera.position.clone().sub(controls.target).normalize();
  resize();
  const f = freeRect(), fov = THREE.MathUtils.degToRad(camera.fov);
  const vfov = 2 * Math.atan(Math.tan(fov / 2) * f.h / f.H), hfov = 2 * Math.atan(Math.tan(fov / 2) * camera.aspect * f.w / f.W);
  let dist = (r * pad) / Math.sin(Math.min(vfov, hfov) / 2);
  if (rig && pad <= 1.25) {
    // Fit the projected box rather than its circumscribed sphere for tall or wide products.
    const right = new THREE.Vector3().crossVectors(camera.up, d).normalize();
    const up = new THREE.Vector3().crossVectors(d, right);
    const p = new THREE.Vector3();
    let required = 0;
    for (const x of [b.min.x,b.max.x]) for (const y of [b.min.y,b.max.y]) for (const z of [b.min.z,b.max.z]) {
      p.set(x,y,z).sub(c);
      const width = Math.abs(p.dot(right)) / Math.tan(hfov / 2);
      const height = Math.abs(p.dot(up)) / Math.tan(vfov / 2);
      required = Math.max(required, p.dot(d) + Math.max(width,height)*1.08);
    }
    if (required > 0) dist = Math.min(required, dist);
  }
  tween = { t: 0, p0: camera.position.clone(), q0: controls.target.clone(), p1: c.clone().add(d.multiplyScalar(dist)), q1: c };
}
function explodedBox() {
  const b = new THREE.Box3();
  for (const p of Object.values(P)) {
    const pb = new THREE.Box3();
    for (const o of p.meshes) pb.expandByObject(o);
    const off = p.home.clone().add(p.ex).sub(p.node.position);
    b.union(pb.translate(off));
  }
  return b;
}
const VIEWS = { front: [0, 0.12, 1], side: [1, 0.12, 0], top: [0, 1, 0.0001], iso: [1, 0.7, 1.15], ...(info.views || {}) };
function view(name) {
  const b = state.mode === "exploded" ? explodedBox() : state.mode === "part" && state.sel ? partBox(state.sel) : new THREE.Box3().setFromObject(root);
  frame(b, state.mode === "part" ? 1.9 : 1.2, new THREE.Vector3(...VIEWS[name]));
}
document.querySelectorAll(".view").forEach((b) => (b.onclick = () => view(b.dataset.view)));

// ---------------- 模式 ----------------
function setMode(mode) {
  state.mode = mode;
  document.querySelectorAll(".mode").forEach((b) => b.classList.toggle("on", b.dataset.mode === mode));
  if (mode === "assembled") { state.target = 0; frameAfter(() => new THREE.Box3().setFromObject(root), 1.2, 0); }
  if (mode === "exploded") { state.target = 1; frameAfter(explodedBox, 1.15, 1); }
  if (mode === "part") {
    state.target = 0;
    if (!state.sel) state.sel = ORDER[0].id;
    select(state.sel, true);
  }
  paint();
}
function frameAfter(fn, pad, t) {
  const save = state.t;
  setExplode(t, true);
  const b = fn();
  setExplode(save, true);
  frame(b, pad);
}
document.querySelectorAll(".mode").forEach((b) => (b.onclick = () => setMode(b.dataset.mode)));
$("#explode").oninput = (e) => {
  state.target = +e.target.value;
  setExplode(state.target);
  const m = state.t > 0.02 ? "exploded" : "assembled";
  if (state.mode !== "part" && m !== state.mode) {
    if (m === "exploded") frame(explodedBox(), 1.15);
    else frameAfter(() => new THREE.Box3().setFromObject(root), 1.2, 0);
    state.mode = m; document.querySelectorAll(".mode").forEach((b) => b.classList.toggle("on", b.dataset.mode === m)); }
};
const toggle = (btn, k) => { $(btn).onclick = () => { state[k] = !state[k]; $(btn).classList.toggle("on", state[k]); if (k === "numbers") tags(); paint(); }; $(btn).classList.toggle("on", state[k]); };
toggle("#ghost", "ghost");
$("#ghost").addEventListener("click", () => {      // 零件模式里打开透视：退远一点，看它在整机里的位置
  if (state.mode === "part" && state.sel) frame(state.ghost ? new THREE.Box3().setFromObject(root) : partBox(state.sel), state.ghost ? 1.15 : 1.9);
});
toggle("#numbers", "numbers");
$("#spin").onclick = () => { controls.autoRotate = !controls.autoRotate; $("#spin").classList.toggle("on", controls.autoRotate); };
addEventListener("keydown", (e) => {
  if (e.target.tagName === "INPUT") return;
  if (e.key === "e" || e.key === "E") setMode(state.mode === "exploded" ? "assembled" : "exploded");
  if (e.key === "Escape") select(null);
  if (e.key === "ArrowRight" && state.sel) step(1);
  if (e.key === "ArrowLeft" && state.sel) step(-1);
});

const ease = (x) => x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
function setExplode(t, quiet = false) {
  state.t = t;
  if (!quiet) $("#explode").value = t;
  const spread = 0.35;
  for (const p of Object.values(P)) {
    const k = THREE.MathUtils.clamp((t - p.rank * spread) / (1 - spread), 0, 1);
    p.node.position.copy(p.home).addScaledVector(p.ex, state.mode === "part" ? 0 : ease(k));
  }
  root.updateMatrixWorld(true);
}

// ---------------- 编号标注 ----------------
const labels = $("#labels");
function tags() {
  labels.replaceChildren();
  if (!state.numbers) return;
  ORDER.forEach((m, i) => {
    const t = document.createElement("div");
    t.className = "tag";
    t.dataset.id = m.id;
    t.textContent = i + 1;
    t.title = m.name;
    t.onclick = () => select(m.id, true);
    labels.append(t);
  });
}
const v = new THREE.Vector3();
function placeTags() {
  if (!state.numbers) return;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  for (const t of labels.children) {
    const p = P[t.dataset.id];
    if (!p.node.visible) { t.style.opacity = 0; continue; }
    partBox(t.dataset.id).getCenter(v).project(camera);
    t.style.left = ((v.x + 1) / 2 * w) + "px";
    t.style.top = ((1 - v.y) / 2 * h) + "px";
    t.style.opacity = v.z < 1 ? 1 : 0;
  }
}

// ---------------- 点选和悬停 ----------------
const ray = new THREE.Raycaster(), ptr = new THREE.Vector2();
let hoverId = null, down = null;
const tip = document.createElement("div");
tip.className = "tip";
tip.hidden = true;
$("#app").append(tip);
function pick(e) {
  const r = canvas.getBoundingClientRect();
  ptr.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ptr, camera);
  const hits = ray.intersectObjects(root.children, true).filter((h) => h.object.visible && h.object.material.opacity > 0.3);
  return hits[0]?.object.userData.pid || null;
}
canvas.addEventListener("pointermove", (e) => {
  if (e.pointerType !== "mouse") return;
  const id = pick(e);
  if (id !== hoverId) { hoverId = id; paint(); }
  tip.hidden = !id;
  if (id) { tip.textContent = metaById[id].name; tip.style.left = e.clientX + "px"; tip.style.top = e.clientY + "px"; }
});
canvas.addEventListener("pointerdown", (e) => (down = [e.clientX, e.clientY]));
canvas.addEventListener("pointerup", (e) => {
  if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return;
  select(pick(e));
});
canvas.addEventListener("dblclick", (e) => { const id = pick(e); if (id) { state.sel = id; setMode("part"); } });

// ---------------- 循环 ----------------
resize();
const fitShadow = () => {
  const b = explodedBox().union(new THREE.Box3().setFromObject(root));
  const s = b.getSize(new THREE.Vector3()), c = b.getCenter(new THREE.Vector3());
  const R = Math.max(s.x, s.y, s.z);
  ground.scale.set(R * 6, R * 6, 1);
  ground.position.set(c.x, FLOOR - R * 0.002, c.z);
  key.position.set(c.x + R * 1.2, c.y + R * 2.2, c.z + R * 1.6);
  key.target.position.copy(c);
  Object.assign(key.shadow.camera, { left: -R * 1.4, right: R * 1.4, top: R * 1.4, bottom: -R * 1.4, near: R * 0.1, far: R * 8 });
  key.shadow.normalBias = R * .0012;
  key.shadow.camera.updateProjectionMatrix();
  camera.near = SIZE / 400;
  camera.far = SIZE * 60;
  camera.updateProjectionMatrix();
  controls.minDistance = SIZE * 0.05;
  controls.maxDistance = SIZE * 12;
};
fitShadow();
const visibleBounds = new THREE.Box3();
if (createRig) {
  scene.remove(ground, key.target, ...scene.children.filter(o => o.isLight));
  rig = createRig(renderer, scene, root, new THREE.Box3().setFromObject(root), explodedBox());
  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = 1.08;
  scene.environmentIntensity = .28;
  canvas.style.filter = "contrast(1.115) saturate(1.18)";
  document.documentElement.dataset.theme = "dark";
  camera.fov = 20;
  camera.updateProjectionMatrix();
}
camera.position.copy(CENTER).add(new THREE.Vector3(...VIEWS.iso).normalize().multiplyScalar(SIZE * 2));
controls.target.copy(CENTER);
frame(new THREE.Box3().setFromObject(root), 1.2, new THREE.Vector3(...VIEWS.iso));
tween.t = 1;
camera.position.copy(tween.p1);
controls.target.copy(tween.q1);
const clock = new THREE.Clock();
renderer.setAnimationLoop(() => {
  const dt = Math.min(clock.getDelta(), 0.05);
  if (Math.abs(state.target - state.t) > 1e-4) setExplode(state.t + Math.sign(state.target - state.t) * Math.min(Math.abs(state.target - state.t), dt * 1.1));
  if (tween && tween.t < 1) {
    tween.t = Math.min(1, tween.t + dt / 0.7);
    const k = ease(tween.t);
    camera.position.lerpVectors(tween.p0, tween.p1, k);
    controls.target.lerpVectors(tween.q0, tween.q1, k);
  }
  controls.update();
  placeTags();
  if (rig) {
    const part = state.mode === "part";
    rig.update(state.t, !part, visibleBounds.setFromObject(root).min.y);
    rig.draw(camera, !(state.sel && state.ghost));
  } else renderer.render(scene, camera);
});
const hash = new URLSearchParams(location.hash.slice(1));
if (hash.get("part") && P[hash.get("part")]) select(hash.get("part"), true);
if (hash.get("mode")) setMode(hash.get("mode"));
$("#loading").classList.add("done");
// 给验收脚本用
window.__viewer = {
  ready: true, parts: Object.keys(P), state,
  setMode, select, setExplode: (t) => { state.target = t; setExplode(t); }, settle: () => { if (tween) tween.t = 1; camera.position.copy(tween?.p1 || camera.position); controls.target.copy(tween?.q1 || controls.target); controls.update(); },
  onScreen: () => {   // 每个看得见的零件中心是否在画面里
    const out = [];
    for (const [id, p] of Object.entries(P)) {
      if (!p.node.visible) continue;
      partBox(id).getCenter(v).project(camera);
      if (Math.abs(v.x) > 1 || Math.abs(v.y) > 1 || v.z > 1) out.push(id);
    }
    return out;
  },
};
