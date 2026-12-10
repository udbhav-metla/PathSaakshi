// One fixed WebGL stage behind the whole page. Scrolling the story flies the camera through
// five beats, all built from the review result: the DPR package as a pile of sheets, the facts
// the documents share (threads), one real disagreement up close, every check as a cube, and the
// KMZ alignment with each located observation pinned to its chainage.
import * as THREE from "three";
import { Line2 } from "three/addons/lines/Line2.js";
import { LineGeometry } from "three/addons/lines/LineGeometry.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { SEV, fmtCh, docPairs, example } from "./util.js";

const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const LITE = matchMedia("(max-width: 768px), (hover: none)").matches;
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
const FONT = { sans: '"Instrument Sans Variable", system-ui, sans-serif', mono: '"JetBrains Mono Variable", Consolas, monospace',
  serif: '"Fraunces Variable", Georgia, serif' };
const ss = (a, b, x) => { const t = Math.min(Math.max((x - a) / (b - a), 0), 1); return t * t * (3 - 2 * t); };
const RED = new THREE.Color("#e5484d"), GREY = new THREE.Color("#6d7585"), BLUE = new THREE.Color("#7fa6c9");
const FAMILY = { GEO: "IRC geometry", CHN: "Chainage", GIS: "Alignment (KMZ)", CST: "Cost estimate",
  XDC: "Cross-document", INT: "Arithmetic", STD: "Standards" };

function seed(s) { let h = 0; for (const ch of s) h = (h * 31 + ch.charCodeAt(0)) >>> 0; return () => ((h = (h * 1664525 + 1013904223) >>> 0) / 4294967296); }

function wrap(g, s, x, y, w, lh, max) {
  let line = "", n = 0;
  for (const wd of s.split(" ")) {
    if (g.measureText(line + wd).width > w && line) { g.fillText(line, x, y); y += lh; line = ""; if (++n >= max) return; }
    line += wd + " ";
  }
  g.fillText(line, x, y);
}

function sheetTexture(code, title, nObs, nClaims) {
  const c = document.createElement("canvas"); c.width = 512; c.height = 704;
  const g = c.getContext("2d");
  g.fillStyle = "#ebe6da"; g.fillRect(0, 0, 512, 704);
  g.fillStyle = "#e8b500"; g.fillRect(0, 0, 512, 16);                       // km-stone cap
  g.fillStyle = "#1b1d24"; g.font = `500 68px ${FONT.mono}`; g.fillText(code, 40, 112);
  g.fillStyle = "#4b4f5c"; g.font = `400 27px ${FONT.sans}`; wrap(g, title, 40, 164, 430, 34, 2);
  const rnd = seed(code);
  for (let i = 0; i < 14; i++) { g.fillStyle = "#cdc7ba"; g.fillRect(40, 258 + i * 24, 150 + rnd() * 280, 7); }
  g.strokeStyle = "#cdc7ba"; g.lineWidth = 2; g.strokeRect(40, 600, 432, 48);
  g.font = `400 22px ${FONT.mono}`; g.fillStyle = "#5d6270"; g.fillText(`${nClaims} facts read`, 54, 632);
  if (nObs) { g.fillStyle = "#c22f33"; g.textAlign = "right"; g.fillText(`${nObs} obs.`, 458, 632); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return t;
}

// a text card as a sprite; rows = [[text, font, color], ...]; h = world height
function card(rows, { h = 0.5, bg = "rgba(11,13,17,0.92)", line = "rgba(236,232,223,0.14)", pad = 20 } = {}) {
  const c = document.createElement("canvas"), g = c.getContext("2d");
  const sizes = rows.map(r => parseInt(r[1].match(/(\d+)px/)[1]));
  let w = 0;
  rows.forEach(r => { g.font = r[1]; w = Math.max(w, g.measureText(r[0]).width); });
  c.width = Math.ceil(w + pad * 2); c.height = Math.ceil(sizes.reduce((a, b) => a + b * 1.3, 0) + pad * 1.6);
  if (bg) { g.fillStyle = bg; g.beginPath(); g.roundRect(1, 1, c.width - 2, c.height - 2, 10); g.fill(); g.strokeStyle = line; g.lineWidth = 2; g.stroke(); }
  let y = pad * 0.8;
  rows.forEach((r, i) => { g.font = r[1]; g.fillStyle = r[2]; g.textBaseline = "top"; g.fillText(r[0], pad, y + sizes[i] * 0.12); y += sizes[i] * 1.3; });
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, transparent: true, depthWrite: false, depthTest: false, fog: false }));
  s.scale.set(h * c.width / c.height, h, 1); s.renderOrder = 10;
  return s;
}

function dust(count, color, pr) {
  const g = new THREE.BufferGeometry(), pos = new Float32Array(count * 3), sp = new Float32Array(count);
  for (let i = 0; i < count; i++) { pos[i * 3] = (Math.random() - 0.5) * 16; pos[i * 3 + 1] = Math.random() * 8; pos[i * 3 + 2] = (Math.random() - 0.5) * 12; sp[i] = 0.4 + Math.random(); }
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3)); g.setAttribute("aSpeed", new THREE.BufferAttribute(sp, 1));
  const m = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    uniforms: { uTime: { value: 0 }, uColor: { value: new THREE.Color(color) }, uSize: { value: 9 * pr } },
    vertexShader: `attribute float aSpeed; uniform float uTime, uSize; varying float vA;
      void main() { vec3 p = position; p.y = mod(p.y + uTime * aSpeed * 0.08, 8.0); p.x += sin(uTime * 0.2 + p.z) * 0.3;
        vec4 mv = modelViewMatrix * vec4(p, 1.0); gl_PointSize = uSize * aSpeed / -mv.z; vA = smoothstep(14.0, 2.0, -mv.z);
        gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `uniform vec3 uColor; varying float vA;
      void main() { float d = length(gl_PointCoord - 0.5); gl_FragColor = vec4(uColor, smoothstep(0.5, 0.0, d) * vA * 0.35); }` });
  const p = new THREE.Points(g, m); p.frustumCulled = false;
  return p;
}

export async function initStage({ R, onHover, onPick }) {
  await document.fonts.ready;
  const canvas = document.getElementById("stage");
  const fail = () => document.body.classList.add("stage-failed");
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, antialias: !LITE, powerPreference: "high-performance" }); }
  catch { fail(); return null; }
  let dpr = Math.min(devicePixelRatio, LITE ? 1 : 1.25);
  renderer.setPixelRatio(dpr);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.shadowMap.enabled = !LITE; renderer.shadowMap.autoUpdate = false;
  canvas.addEventListener("webglcontextlost", e => { e.preventDefault(); fail(); });

  const bg = new THREE.Color(css("--bg"));
  const scene = new THREE.Scene();
  scene.background = bg; scene.fog = new THREE.FogExp2(bg, 0.014);
  scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = 0.22;
  renderer.toneMappingExposure = 0.9;
  const cam = new THREE.PerspectiveCamera(35, innerWidth / innerHeight, 0.1, 400);

  const key = new THREE.DirectionalLight(0xfff1dd, 1.3); key.position.set(5, 11, 7); key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024); Object.assign(key.shadow.camera, { left: -9, right: 9, top: 9, bottom: -9, far: 40 });
  key.shadow.bias = -0.0004;
  const rimA = new THREE.SpotLight(css("--accent"), 90, 30, 0.6, 0.8); rimA.position.set(-6, 6, -6);
  const rimB = new THREE.SpotLight(css("--accent-2"), 60, 30, 0.6, 0.8); rimB.position.set(7, 4, -5);
  scene.add(key, rimA, rimB, new THREE.AmbientLight(0xffffff, 0.25));
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(400, 400), new THREE.ShadowMaterial({ opacity: 0.45 }));
  floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);

  // ------------------------------------------------------------ set 1: the package
  const docs = Object.keys(R.documents);
  const obsBy = {}, factsBy = {};
  R.findings.forEach(f => new Set(f.evidence.map(e => e.doc)).forEach(d => obsBy[d] = (obsBy[d] || 0) + 1));
  R.claims.forEach(c => factsBy[c.doc] = (factsBy[c.doc] || 0) + 1);
  const { ex, ev: exEv } = example(R);
  const exDocs = exEv.map(e => e.doc);
  // order: example pair in the middle of the front row, DPR on top of the pile
  const rest = docs.filter(d => !exDocs.includes(d));
  const front = [...rest.slice(0, 3), ...exDocs, ...rest.slice(3, 5)];
  const order = [...front, ...rest.slice(5)];
  const pileOrder = [...docs.filter(d => d !== "DPR"), ...(docs.includes("DPR") ? ["DPR"] : [])];

  const sheets = {}, sheetList = [];
  const flat = new THREE.Quaternion().setFromEuler(new THREE.Euler(-Math.PI / 2, 0, 0));
  const tmpM = new THREE.Matrix4();
  order.forEach((d, i) => {
    const row = i < 7 ? 0 : 1, j = row ? i - 7 : i, n = row ? order.length - 7 : 7;
    const a = (j - (n - 1) / 2) * 0.32 + (row ? 0.16 : 0);
    const home = new THREE.Vector3(Math.sin(a) * 7, row ? 4.1 : 1.55, -(1 - Math.cos(a)) * 7 - row * 1.2);
    const homeQ = new THREE.Quaternion().setFromRotationMatrix(tmpM.lookAt(new THREE.Vector3(0, home.y, 16), home, new THREE.Vector3(0, 1, 0)));
    const k = pileOrder.indexOf(d), r = seed(d);
    const pile = new THREE.Vector3((r() - 0.5) * 0.3, 0.02 + k * 0.035, 1.6 + (r() - 0.5) * 0.3);
    const pileQ = flat.clone().multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), (r() - 0.5) * 0.5));
    const tex = sheetTexture(d, R.documents[d].title, obsBy[d] || 0, factsBy[d] || 0);
    const edge = new THREE.MeshStandardMaterial({ color: 0xd9d3c4, roughness: 0.9 });
    const face = new THREE.MeshStandardMaterial({ map: tex, roughness: 0.82 });
    const m = new THREE.Mesh(new THREE.BoxGeometry(1.6, 2.2, 0.02), [edge, edge, edge, edge, face, edge]);
    m.castShadow = m.receiveShadow = true;
    m.userData = { doc: d, home, homeQ, pile, pileQ, k };
    scene.add(m); sheets[d] = m; sheetList.push(m);
  });

  const pairs = docPairs(R);
  const threads = [];
  const exKey = exDocs.slice().sort().join("|");
  pairs.forEach((kind, k) => {
    const [a, b] = k.split("|");
    const geo = new LineGeometry(); geo.setPositions(new Float32Array(48 * 3)); geo.instanceCount = 0;
    const mat = new LineMaterial({ color: GREY.clone(), linewidth: kind === "bad" ? 2.6 : 1.4, transparent: true, opacity: 0.7, worldUnits: false });
    const line = new Line2(geo, mat); line.frustumCulled = false; scene.add(line);
    const pulse = new THREE.Mesh(new THREE.SphereGeometry(kind === "bad" ? 0.06 : 0.04, 12, 12),
      new THREE.MeshBasicMaterial({ color: kind === "bad" ? 0xff6b6f : 0xaab3c5, transparent: true }));
    scene.add(pulse);
    threads.push({ a: sheets[a], b: sheets[b], line, pulse, kind, ex: k === exKey, off: Math.random(),
      curve: new THREE.QuadraticBezierCurve3(new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()) });
  });

  // the example, up close: what each document says
  const callouts = exEv.map(e => {
    const where = e.page ? `page ${e.page}` : (e.locator || "").replace("!", " Ãƒâ€šÃ‚Â· ");
    const s = card([[`${e.doc} Ãƒâ€šÃ‚Â· ${where}`, `400 26px ${FONT.mono}`, "#a9adb6"], [String(e.value).replace(/ x /g, " ÃƒÆ’Ã¢â‚¬â€ "), `500 64px ${FONT.serif}`, "#ece8df"]], { h: 0.5 });
    scene.add(s); return s;
  });

  // ------------------------------------------------------------ set 2: every check as a cube
  const T0 = new THREE.Vector3(44, 0, 0);
  const fams = Object.keys(FAMILY).filter(k => R.stats.checks[k]).sort((a, b) => R.stats.checks[b] - R.stats.checks[a]);
  const nAll = fams.reduce((s, k) => s + R.stats.checks[k], 0), nFail = fams.reduce((s, k) => s + R.stats.checks[k] - (R.stats.passed[k] || 0), 0);
  const cube = new THREE.BoxGeometry(0.2, 0.2, 0.2);
  const passMesh = new THREE.InstancedMesh(cube, new THREE.MeshStandardMaterial({ color: 0xb9bcc4, roughness: 0.45, metalness: 0.1 }), nAll - nFail);
  const failMesh = new THREE.InstancedMesh(cube, new THREE.MeshStandardMaterial({ color: 0xe5484d, emissive: 0xe5484d, emissiveIntensity: 1.4, roughness: 0.4 }), Math.max(nFail, 1));
  passMesh.castShadow = failMesh.castShadow = true;
  scene.add(passMesh, failMesh);
  const cubes = [];   // {mesh, i, pos, layer}
  const FP = 6, PITCH = 0.25, GAP = 2.0, maxLayers = Math.ceil(Math.max(...fams.map(k => R.stats.passed[k] || 0)) / (FP * FP));
  let ip = 0, iff = 0;
  const towerLabels = [];
  fams.forEach((k, t) => {
    const x0 = T0.x + (t - (fams.length - 1) / 2) * GAP, n = R.stats.checks[k], p = R.stats.passed[k] || 0;
    for (let i = 0; i < n; i++) {
      const failed = i >= p, j = failed ? i - p : i, L = Math.floor(j / (FP * FP)), c = j % (FP * FP);
      const pos = new THREE.Vector3(x0 + ((c % FP) - (FP - 1) / 2) * PITCH, 0.1 + L * PITCH + (failed ? Math.ceil(p / (FP * FP)) * PITCH + 0.35 : 0), T0.z + (Math.floor(c / FP) - (FP - 1) / 2) * PITCH);
      cubes.push({ mesh: failed ? failMesh : passMesh, i: failed ? iff++ : ip++, pos, u: (failed ? maxLayers + 1 : L) / (maxLayers + 2) });
    }
    const lab = card([[FAMILY[k], `500 28px ${FONT.sans}`, "#ece8df"], [`${p.toLocaleString("en-IN")} of ${n.toLocaleString("en-IN")} passed`, `400 22px ${FONT.mono}`, p < n ? "#ff8a8d" : "#8e94a0"]], { h: 0.72, bg: null });
    lab.position.set(x0, -0.1, T0.z + 1.4); lab.center.set(0.5, 1); scene.add(lab); towerLabels.push(lab);
  });
  const dummy = new THREE.Object3D();
  let lastBuild = -1;
  function build(b) {
    if (Math.abs(b - lastBuild) < 1e-4) return;
    lastBuild = b;
    cubes.forEach(c => {
      const g = ss(c.u * 0.75, c.u * 0.75 + 0.25, b);
      dummy.position.copy(c.pos); dummy.position.y += (1 - g) * 4;
      dummy.scale.setScalar(g < 0.01 ? 0.0001 : 1); dummy.updateMatrix();
      c.mesh.setMatrixAt(c.i, dummy.matrix);
    });
    passMesh.instanceMatrix.needsUpdate = failMesh.instanceMatrix.needsUpdate = true;
  }
  build(0);

  // ------------------------------------------------------------ set 3: the road
  const ROAD = new THREE.Vector3(6, 0, -78);
  const mk = R.corridor.markers;
  const lat0 = mk.reduce((s, m) => s + m.lat, 0) / mk.length, lon0 = mk.reduce((s, m) => s + m.lon, 0) / mk.length;
  const kx = 111.32 * Math.cos(lat0 * Math.PI / 180), kz = 110.54;
  const P = (lat, lon) => new THREE.Vector3((lon - lon0) * kx, 0, -(lat - lat0) * kz).add(ROAD);
  const pts = mk.map(m => P(m.lat, m.lon)), chain = mk.map(m => m.c);
  function ribbon(i0, i1, half, y, mat) {
    const pos = [], idx = [];
    for (let i = i0; i <= i1; i++) {
      const a = pts[Math.max(i - 1, 0)], b = pts[Math.min(i + 1, pts.length - 1)];
      const d = new THREE.Vector3().subVectors(b, a).normalize(), n = new THREE.Vector3(-d.z, 0, d.x).multiplyScalar(half);
      pos.push(pts[i].x + n.x, y, pts[i].z + n.z, pts[i].x - n.x, y, pts[i].z - n.z);
      if (i < i1) { const k = (i - i0) * 2; idx.push(k, k + 1, k + 2, k + 1, k + 3, k + 2); }
    }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
    return new THREE.Mesh(g, mat);
  }
  const asphalt = ribbon(0, pts.length - 1, 0.45, 0.03, new THREE.MeshStandardMaterial({ color: 0x3a404d, roughness: 0.85, side: THREE.DoubleSide }));
  scene.add(asphalt);
  const roadTotal = asphalt.geometry.index.count;
  const centre = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts.map(p => p.clone().setY(0.06))),
    new THREE.LineDashedMaterial({ color: 0xe8b500, dashSize: 0.25, gapSize: 0.3 }));
  centre.computeLineDistances(); scene.add(centre);
  const idxAt = c => chain.reduce((bi, v, i) => Math.abs(v - c) < Math.abs(chain[bi] - c) ? i : bi, 0);
  const bands = [];
  (R.corridor.spans || []).forEach(([a, b, lab]) => {
    const i0 = idxAt(a), i1 = idxAt(b); if (i1 <= i0) return;
    const band = ribbon(i0, i1, 1.0, 0.01, new THREE.MeshBasicMaterial({ color: 0x7fa6c9, transparent: true, opacity: 0.22, side: THREE.DoubleSide, depthWrite: false }));
    const s = card([[lab, `400 26px ${FONT.sans}`, "#a9c4de"]], { h: 0.6, bg: null }); s.position.copy(pts[(i0 + i1) >> 1]).setY(1.4);
    scene.add(band, s); bands.push(band, s);
  });
  const grid = new THREE.GridHelper(120, 60, 0x1c2029, 0x14171e); grid.position.copy(ROAD).setY(0.001); scene.add(grid);
  const stoneGeo = new THREE.BoxGeometry(0.34, 0.5, 0.16), capGeo = new THREE.BoxGeometry(0.36, 0.14, 0.18);
  const white = new THREE.MeshStandardMaterial({ color: 0xece8df, roughness: 0.7 }), yellow = new THREE.MeshStandardMaterial({ color: 0xe8b500, roughness: 0.5 });
  const stones = [];
  mk.forEach((m, i) => {
    if (Math.round(m.c) % 5000 !== 0) return;
    const st = new THREE.Group();
    const body = new THREE.Mesh(stoneGeo, white); body.position.y = 0.25;
    const cap = new THREE.Mesh(capGeo, yellow); cap.position.y = 0.55;
    const lb = card([[String(Math.round(m.c / 1000)), `500 30px ${FONT.mono}`, "#14110a"]], { h: 0.5, bg: "#ece8df", line: "#e8b500", pad: 12 });
    lb.position.y = 1.1;
    st.add(body, cap, lb); st.position.set(pts[i].x + 0.8, 0, pts[i].z); st.userData.i = i; st.scale.setScalar(0.0001);
    scene.add(st); stones.push(st);
  });
  const H = { Critical: 7, Major: 5.5, Minor: 4, Advisory: 2.8 };
  const pins = [];
  R.findings.filter(f => f.lat != null).forEach((f, k) => {
    const col = new THREE.Color(SEV[f.severity]);
    const pin = new THREE.Group();
    const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 1, 8), new THREE.MeshBasicMaterial({ color: col }));
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.28, 24, 24), new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.9, roughness: 0.3 }));
    const ring = new THREE.Mesh(new THREE.RingGeometry(0.32, 0.46, 32), new THREE.MeshBasicMaterial({ color: col, side: THREE.DoubleSide, transparent: true, opacity: 0.55 }));
    ring.rotation.x = -Math.PI / 2; ring.position.y = 0.07;
    const lb = card([[f.id, `500 28px ${FONT.mono}`, SEV[f.severity]], [fmtCh(f.chainage_from), `400 24px ${FONT.mono}`, "#a9adb6"]], { h: 0.62 });
    lb.center.set(0.5, 0);
    pin.add(stem, head, ring, lb);
    const p = P(f.lat, f.lon), near = pins.filter(o => o.base.distanceTo(p) < 0.6).length;
    pin.position.set(p.x + near * 0.8, 0, p.z - near * 0.5);
    pin.userData = { f, h: H[f.severity], k, head, stem, lb };
    head.userData.f = f;
    scene.add(pin); pins.push({ pin, base: p });
  });
  const rbox = new THREE.Box3().setFromPoints(pts), rc = rbox.getCenter(new THREE.Vector3()), rs = rbox.getSize(new THREE.Vector3()).length();

  const motes = dust(LITE ? 220 : 600, css("--accent"), renderer.getPixelRatio());
  if (!REDUCED) scene.add(motes);

  // ------------------------------------------------------------ camera beats
  const exMid = exDocs.length ? sheets[exDocs[0]].userData.home.clone().add(sheets[exDocs[1]].userData.home).multiplyScalar(0.5) : new THREE.Vector3(0, 1.5, 0);
  const V = (x, y, z) => new THREE.Vector3(x, y, z);
  // pos, look, and a sideways shift of the look point that moves the subject away from the copy (wide screens only)
  const beats = [
    { pos: V(2.6, 5.2, 7.6), look: V(0, 0.2, 1.6), shift: -2.2 },
    { pos: V(0, 4, 23), look: V(0, 2.6, -1.5), shift: 4.2 },
    { pos: exMid.clone().add(V(-0.6, 1.0, 11)), look: exMid.clone().add(V(0, 0.8, 0)), shift: -3.2 },
    { pos: T0.clone().add(V(-2, 7.5, 25)), look: T0.clone().add(V(0, 1.2, 0)), shift: 4.6 },
    { pos: rc.clone().add(V(-rs * 0.08, rs * 0.42, rs * 0.86)), look: rc.clone().add(V(0, rs * 0.14, 0)), shift: rs * 0.09 },   // whole alignment in view, at any road size
  ];

  // ------------------------------------------------------------ input
  const pointer = { x: 0, y: 0, cx: -1, cy: -1, at: 0, dirty: false };
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  let hot = null, p = 0, target = 0, live = true;
  addEventListener("pointermove", e => {
    pointer.x = (e.clientX / innerWidth) * 2 - 1; pointer.y = -(e.clientY / innerHeight) * 2 + 1;
    pointer.cx = e.clientX; pointer.cy = e.clientY; pointer.at = performance.now(); pointer.dirty = true;
  }, { passive: true });
  // raycasting also hits hidden objects, so only pins that have risen are candidates
  const pinAt = (x, y) => {
    if (p <= 3.55) return null;
    ray.setFromCamera(ndc.set((x / innerWidth) * 2 - 1, -(y / innerHeight) * 2 + 1), cam);
    return ray.intersectObjects(pins.filter(o => o.pin.visible).map(o => o.pin.userData.head))[0]?.object.userData.f || null;
  };
  addEventListener("click", e => {          // works for taps too: picks at the click point, not from hover
    if (!live || e.target.closest("a,button,input,textarea,li")) return;
    const f = pinAt(e.clientX, e.clientY);
    if (f) onPick(f.id);
  });
  function pickHover() {
    if (!live || pointer.cx < 0 || LITE) { if (hot) { hot = null; onHover(null); } return; }
    let h = null;
    if (p < 2.6) {
      ray.setFromCamera(ndc.set(pointer.x, pointer.y), cam);
      const hit = ray.intersectObjects(sheetList)[0]; if (hit) h = { doc: hit.object.userData.doc };
    } else { const f = pinAt(pointer.cx, pointer.cy); if (f) h = { f }; }
    const same = h && hot && h.doc === hot.doc && h.f === hot.f;
    if (!same) { hot = h; document.body.style.cursor = h?.f ? "pointer" : ""; }
    onHover(h && { ...h, x: pointer.cx, y: pointer.cy, title: h.doc && R.documents[h.doc].title, obs: h.doc && (obsBy[h.doc] || 0), facts: h.doc && (factsBy[h.doc] || 0) });
  }

  function resize() {
    cam.aspect = innerWidth / innerHeight; cam.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight, false);
    threads.forEach(t => t.line.material.resolution.set(innerWidth, innerHeight));
  }
  addEventListener("resize", resize); resize();

  // ------------------------------------------------------------ frame
  const cover = document.querySelector(".stage-cover");
  const clock = new THREE.Clock();
  const pA = new THREE.Vector3(), pB = new THREE.Vector3(), mid = new THREE.Vector3(), camPos = new THREE.Vector3(), camLook = new THREE.Vector3();
  const rightV = new THREE.Vector3();
  let frames = 0, acc = 0, last = performance.now(), fps = 60, skip = 0, lastP = -1, paused = false;

  function placeCamera(t) {
    const i = Math.min(Math.floor(p), beats.length - 2), f = ss(0.2, 0.85, p - i);
    const A = beats[i], B = beats[i + 1];
    camPos.lerpVectors(A.pos, B.pos, f); camLook.lerpVectors(A.look, B.look, f);
    const portrait = cam.aspect < 1, shift = portrait ? 0 : A.shift + (B.shift - A.shift) * f;
    rightV.subVectors(camLook, camPos).cross(cam.up).setY(0).normalize();
    camLook.addScaledVector(rightV, shift);
    if (portrait) { camPos.sub(camLook).multiplyScalar(1.9).add(camLook); camLook.y += 2.6; }   // phones: subject low, copy above
    else if (cam.aspect < 1.3) camPos.sub(camLook).multiplyScalar(1.25).add(camLook);
    if (!REDUCED && !LITE) { camPos.x += pointer.x * 0.35; camPos.y += pointer.y * 0.2; camPos.x += Math.sin(t * 0.15) * 0.15; }
    cam.position.copy(camPos); cam.lookAt(camLook);
  }

  function tick() {
    const now = performance.now(), dt = now - last; last = now;
    if (paused || document.hidden || (cover && cover.getBoundingClientRect().top <= 0)) return;
    const idle = Math.abs(target - p) < 1e-3 && now - pointer.at > 1500;
    if (idle && ++skip % 3) return;
    const t = clock.getElapsedTime();
    acc += dt; if (++frames === 90) { fps = 1000 / (acc / frames); if (fps < 42 && dpr > 1) { dpr = Math.max(1, dpr - 0.25); renderer.setPixelRatio(dpr); resize(); } frames = 0; acc = 0; }
    p += REDUCED ? target - p : (target - p) * (1 - Math.exp(-Math.min(dt, 100) / 90));   // frame-rate independent

    // package: pile to arc, threads draw, disagreements turn red
    const pkg = p < 3.2, moved = Math.abs(p - lastP) > 1e-4;
    if (moved && pkg && renderer.shadowMap.enabled) renderer.shadowMap.needsUpdate = true;
    sheetList.forEach(m => {
      m.visible = pkg;
      if (!pkg) return;
      const u = m.userData, k = ss(0.12 + u.k * 0.022, 0.62 + u.k * 0.022, p);
      m.position.lerpVectors(u.pile, u.home, k); m.position.y += Math.sin(k * Math.PI) * 1.4;
      m.quaternion.slerpQuaternions(u.pileQ, u.homeQ, k);
      const s = hot?.doc === u.doc ? 1.08 : 1; m.scale.lerp(pA.set(s, s, s), 0.15);
    });
    const draw = ss(0.6, 0.95, p), red = ss(1.25, 1.75, p), focus = ss(1.6, 2.0, p);
    threads.forEach(th => {
      const on = pkg && draw > 0;
      th.line.visible = th.pulse.visible = on;
      if (!on) return;
      if (moved) {
      pA.copy(th.a.position); pB.copy(th.b.position);
      mid.addVectors(pA, pB).multiplyScalar(0.5); mid.y += 0.9 + pA.distanceTo(pB) * 0.12; mid.z += 0.8;
      th.curve.v0.copy(pA); th.curve.v1.copy(mid); th.curve.v2.copy(pB);
      const buf = th.line.geometry.attributes.instanceStart.data, a = buf.array, ps = th.curve.getPoints(47);
      for (let i = 0; i < 47; i++) { a.set([ps[i].x, ps[i].y, ps[i].z, ps[i + 1].x, ps[i + 1].y, ps[i + 1].z], i * 6); }
      buf.needsUpdate = true;
      th.line.geometry.instanceCount = Math.floor(47 * draw);
      }
      const bad = th.kind === "bad";
      th.line.material.color.copy(GREY).lerp(bad ? RED : BLUE, bad ? red : red * 0.5);
      const lit = hot?.doc && (th.a.userData.doc === hot.doc || th.b.userData.doc === hot.doc);
      let o = bad ? 0.55 + 0.45 * red : 0.6 - 0.35 * red;
      if (focus > 0 && !th.ex) o *= 1 - 0.75 * focus;
      if (hot?.doc && !lit) o *= 0.3;
      th.line.material.opacity = o;
      th.curve.getPoint(((REDUCED ? 0.5 : t * (bad ? 0.09 : 0.14)) + th.off) % 1, th.pulse.position);
      th.pulse.material.opacity = draw * o;
      if (bad && red > 0) th.pulse.material.color.copy(RED);
    });
    const co = ss(1.55, 1.95, p) * (1 - ss(2.3, 2.6, p));
    callouts.forEach((s, i) => {
      s.visible = co > 0.01; s.material.opacity = co;
      s.position.copy(sheets[exDocs[i]].position); s.position.y += 1.75 + i * 0.0; s.position.z += 0.3;
    });

    // checks
    const b = ss(2.3, 3.05, p);
    const towers = p > 1.8 && p < 4.4;
    passMesh.visible = failMesh.visible = towers;
    if (towers) build(b);
    towerLabels.forEach(l => { l.visible = towers; l.material.opacity = ss(2.7, 3.0, p); });
    failMesh.material.emissiveIntensity = 1.1 + (REDUCED ? 0 : Math.sin(t * 2) * 0.3);

    // road
    const rk = ss(3.2, 3.85, p), roadOn = p > 2.8;
    asphalt.visible = centre.visible = grid.visible = roadOn;
    bands.forEach(o => o.visible = roadOn && rk > 0.6);
    asphalt.geometry.setDrawRange(0, Math.floor(roadTotal * rk / 6) * 6);
    centre.geometry.setDrawRange(0, Math.floor(pts.length * rk));
    stones.forEach(s => { s.visible = roadOn; s.scale.setScalar(Math.max(0.0001, ss(0, 1, (rk * pts.length - s.userData.i) / 20))); });
    pins.forEach(({ pin }) => {
      const u = pin.userData, g = ss(3.55 + u.k * 0.03, 3.85 + u.k * 0.03, p), h = Math.max(0.001, u.h * g);
      pin.visible = roadOn && g > 0.001;
      u.stem.scale.y = h; u.stem.position.y = h / 2; u.head.position.y = h; u.lb.position.y = h + 0.45;
      u.head.scale.setScalar(hot?.f === u.f ? 1.35 : 1);
    });

    // light follows the set in view
    rimA.position.copy(camLook).add(pA.set(-6, 6, -6)); rimA.target.position.copy(camLook); rimA.target.updateMatrixWorld();
    rimB.position.copy(camLook).add(pA.set(7, 4, -5)); rimB.target.position.copy(camLook); rimB.target.updateMatrixWorld();
    motes.position.copy(camLook).y = 0;
    motes.material.uniforms.uTime.value = t;

    placeCamera(t);
    if (moved || pointer.dirty) pickHover();
    pointer.dirty = false; lastP = p;
    renderer.render(scene, cam);
  }

  renderer.setAnimationLoop(tick);
  tick();
  document.body.classList.add("stage-ready");
  const api = {
    setProgress: v => { target = v; },
    setLive: v => { live = v; if (!v && hot) { hot = null; onHover(null); document.body.style.cursor = ""; } },
    setPaused: v => { paused = v; },
    pinAt: (x, y) => pinAt(x, y)?.id || null,
    get fps() { return fps; }, get dpr() { return dpr; }, get p() { return p; },
  };
  window.__stage = api;   // shortcut: exposed for the self-test; harmless on a local-only tool
  return api;
}
