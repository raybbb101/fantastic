// The dandelion life cycle (seed → sprout → rosette → bud → flower → clock) and the
// flying seeds. All meshes come from the Blender-made glTF files in /assets.
import * as THREE from 'three';

const ALPHA_CUT = ['Ligule', 'Bract', 'Leaf', 'LeafB', 'LeafYoung', 'Cotyledon'];

export function fixMaterials(root) {
  root.traverse((o) => {
    if (!o.isMesh) return;
    const mats = Array.isArray(o.material) ? o.material : [o.material];
    for (const m of mats) {
      if (ALPHA_CUT.includes(m.name)) {
        m.transparent = false;
        m.alphaTest = 0.5;
        m.alphaToCoverage = true;
        m.depthWrite = true;
        m.side = THREE.DoubleSide;
      } else if (m.name === 'Pappus') {
        m.transparent = true;
        m.alphaTest = 0.02;
        m.depthWrite = false;
        m.side = THREE.DoubleSide;
        m.envMapIntensity = 0.6;
        m.roughness = 0.8;
      } else {
        m.side = THREE.DoubleSide;
      }
      if (m.name === 'Ligule') {
        m.roughness = 0.55;
        m.envMapIntensity = 0.8;
        // a touch of self-illumination imitates the translucency of the petals
        m.emissive = new THREE.Color(0x3a2800);
        m.emissiveMap = m.map;
      }
      if (m.name.startsWith('Leaf') || m.name === 'Cotyledon') {
        m.envMapIntensity = 0.7;
      }
    }
  });
}

/** geometry+material pairs of the seed model */
export function seedParts(gltfScene) {
  const parts = [];
  gltfScene.updateMatrixWorld(true);
  gltfScene.traverse((o) => {
    if (o.isMesh) parts.push({ geometry: o.geometry, material: o.material });
  });
  return parts;
}

/** A set of instanced seeds sharing one transform per instance. */
export class SeedSet {
  constructor(parts, capacity) {
    this.group = new THREE.Group();
    this.meshes = parts.map((p) => {
      const m = new THREE.InstancedMesh(p.geometry, p.material, capacity);
      m.frustumCulled = false;
      m.count = 0;
      m.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
      this.group.add(m);
      return m;
    });
    this.capacity = capacity;
  }
  set count(n) { for (const m of this.meshes) m.count = n; }
  get count() { return this.meshes[0].count; }
  setMatrixAt(i, mat) { for (const m of this.meshes) m.setMatrixAt(i, mat); }
  commit() { for (const m of this.meshes) m.instanceMatrix.needsUpdate = true; }
}

const clamp01 = (x) => Math.min(1, Math.max(0, x));
const ph = (t, a, b) => clamp01((t - a) / (b - a));
const easeIO = (x) => x * x * (3 - 2 * x);
const easeOut = (x) => 1 - Math.pow(1 - x, 3);
const easeBack = (x) => 1 + 2.2 * Math.pow(x - 1, 3) + 1.2 * Math.pow(x - 1, 2);

function setMorph(obj, name, v) {
  obj.traverse((m) => {
    if (m.morphTargetDictionary && name in m.morphTargetDictionary) {
      m.morphTargetInfluences[m.morphTargetDictionary[name]] = v;
    }
  });
}

const _m = new THREE.Matrix4();
const _q = new THREE.Quaternion();
const _p = new THREE.Vector3();
const _s = new THREE.Vector3();
const UP = new THREE.Vector3(0, 1, 0);

export const PLANT_SCALE = 0.62;

export const TIMELINE = {
  seedLand: 1.8, sink: [2.6, 3.6], sprout: [3.3, 6.4], leaves: 5.4, stem: [8.4, 12.0], bloom: [12.0, 14.2],
  close: [17.2, 18.6], toSeed: [18.6, 21.8], ready: 21.8,
};

export class Plant {
  constructor(assets, sparkles) {
    this.sparkles = sparkles;
    this.root = new THREE.Group();
    this.root.scale.setScalar(PLANT_SCALE);
    this.t = 0;
    this.ready = false;
    this.done = false;

    // --- the seed that appears on the palm
    this.seed = assets.seed.clone(true);
    this.seed.scale.setScalar(0.0001);
    this.root.add(this.seed);

    // --- sprout
    this.sprout = assets.sprout.clone(true);
    this.sprout.scale.setScalar(0.0001);
    this.root.add(this.sprout);

    // --- full plant
    this.dand = assets.dandelion.clone(true);
    this.root.add(this.dand);
    const g = (n) => this.dand.getObjectByName(n);
    this.leaves = [];
    for (let i = 0; i < 12; i++) {
      const l = g('Leaf_' + i);
      if (l) { l.scale.setScalar(0.0001); this.leaves.push(l); }
    }
    this.stem = g('Stem');
    this.head = g('Head');
    this.flower = g('FlowerHead');
    this.inv = g('Involucre');
    this.recept = g('Receptacle');
    this.seedHead = g('SeedHead');
    this.tip0 = this.head.position.clone();
    this.stem.scale.set(1, 0.0001, 1);
    this.head.scale.setScalar(0.0001);
    setMorph(this.flower, 'Closed', 1);
    setMorph(this.inv, 'Closed', 1);

    // --- seeds on the clock: Blender exported their sockets as empties
    const pts = this.seedHead.children.filter((c) => c.name.startsWith('SeedPt'));
    this.n = pts.length;
    this.open = pts.map((p) => ({ p: p.position.clone(), q: p.quaternion.clone() }));
    pts.forEach((p) => this.seedHead.remove(p));
    this.attached = new Array(this.n).fill(true);
    this.headSeeds = new SeedSet(assets.seedParts, this.n);
    this.headSeeds.count = this.n;
    this.seedHead.add(this.headSeeds.group);
    this.openness = 0;
    this.bundle = 0;
    this._writeHeadSeeds();
    this.recept.visible = false;
  }

  _writeHeadSeeds() {
    const o = easeIO(this.openness);
    for (let i = 0; i < this.n; i++) {
      if (!this.attached[i]) {
        _m.makeScale(0, 0, 0);
      } else {
        const s = this.open[i];
        // closed bundle: seeds point up, pappus squeezed together
        _p.copy(s.p).multiplyScalar(0.3 + 0.7 * o);
        _p.y += (1 - o) * 0.004;
        _q.identity().slerp(s.q, 0.15 + 0.85 * o);
        const b = this.bundle;
        _s.set((0.3 + 0.7 * o) * b, (0.85 + 0.15 * o) * b, (0.3 + 0.7 * o) * b);
        _m.compose(_p, _q, _s);
      }
      this.headSeeds.setMatrixAt(i, _m);
    }
    this.headSeeds.commit();
  }

  /** world-space info of seed i (for detaching) */
  seedWorld(i, outMatrix, outDir) {
    const s = this.open[i];
    _m.compose(s.p, s.q, _s.set(1, 1, 1));
    outMatrix.multiplyMatrices(this.seedHead.matrixWorld, _m);
    outDir.copy(UP).applyQuaternion(s.q).transformDirection(this.seedHead.matrixWorld);
  }

  hint() {
    const t = this.t, T = TIMELINE;
    if (t < T.sink[0]) return '手のひらに種がやってきた…';
    if (t < T.sprout[0] + 1) return '種が手のひらに根づいていく…';
    if (t < T.leaves + 2) return '芽が出た！🌱';
    if (t < T.stem[0]) return 'ぐんぐん育ってる…';
    if (t < T.bloom[0]) return 'つぼみがついた！';
    if (t < T.close[0]) return '花が咲いた！🌼';
    if (t < T.ready) return '花がとじて…綿毛になるよ';
    return null;
  }

  update(dt) {
    const t = (this.t += dt);
    const T = TIMELINE;
    // ---------------- seed lands on the palm
    if (t < T.sink[1] + 0.1) {
      const land = easeOut(ph(t, 0, T.seedLand));
      const appear = easeOut(ph(t, 0, 0.5));
      const sink = easeIO(ph(t, T.sink[0], T.sink[1]));
      this.seed.position.set(Math.sin(t * 2.2) * 0.02 * (1 - land), 0.16 * (1 - land) + 0.002 - sink * 0.006, 0);
      this.seed.rotation.set(0, t * 0.8, (1 - land) * Math.sin(t * 3) * 0.25 + easeIO(ph(t, T.seedLand - 0.2, T.seedLand + 0.6)) * 1.25);
      this.seed.scale.setScalar(Math.max(0.0001, 2.6 * appear * (1 - sink)));
      if (t > 0.2 && t < T.seedLand && Math.random() < 0.5) this.sparkles.emit(this.seed.getWorldPosition(_p), 1, { life: 0.8, spread: 0.01, up: 0.02 });
      if (!this._burst && t > (T.sink[0] + T.sink[1]) / 2) {
        this._burst = true;
        this.sparkles.emit(this.root.getWorldPosition(_p), 60, { spread: 0.02, speed: 0.12, up: 0.08, life: 1.4 });
      }
    } else {
      this.seed.visible = false;
    }
    // ---------------- sprout
    const sp = easeOut(ph(t, T.sprout[0], T.sprout[1]));
    const fade = easeIO(ph(t, T.leaves + 0.6, T.leaves + 2.2));
    this.sprout.scale.setScalar(Math.max(0.0001, (0.15 + 1.9 * sp) * (1 - fade) * (t > T.sprout[0] ? 1 : 0)));
    this.sprout.rotation.y = 0.3 * sp;
    // ---------------- rosette
    this.leaves.forEach((l, i) => {
      const a = T.leaves + i * 0.32;
      const k = easeOut(ph(t, a, a + 2.8));
      l.scale.setScalar(Math.max(0.0001, 0.1 + 0.9 * k) * (t > a ? 1 : 0.0001));
    });
    // ---------------- stem with bud, bloom, close, seed head
    const sy = easeIO(ph(t, T.stem[0], T.stem[1])) + 0.16 * easeIO(ph(t, T.toSeed[0], T.toSeed[1]));
    const grow = t > T.stem[0];
    this.stem.scale.set(1, grow ? Math.max(0.0001, sy) : 0.0001, 1);
    this.head.position.set(this.tip0.x * Math.min(1, sy), this.tip0.y * sy, this.tip0.z * Math.min(1, sy));
    this.head.scale.setScalar(grow ? 0.35 + 0.65 * easeOut(ph(t, T.stem[0], T.stem[1])) : 0.0001);
    const bloom = easeIO(ph(t, T.bloom[0], T.bloom[1]));
    const close = easeIO(ph(t, T.close[0], T.close[1]));
    const closed = 1 - bloom + close;
    const toSeed = ph(t, T.toSeed[0], T.toSeed[1]);
    setMorph(this.flower, 'Closed', Math.min(1, closed));
    this.flower.scale.setScalar(Math.max(0.0001, 1 - easeIO(ph(t, T.toSeed[0], T.toSeed[0] + 1.1))));
    this.flower.visible = toSeed < 0.4;
    setMorph(this.inv, 'Closed', t < T.toSeed[0] ? Math.min(1, closed) : 1 - easeIO(ph(t, T.toSeed[0] + 0.3, T.toSeed[0] + 2.0)));
    setMorph(this.inv, 'Reflexed', easeIO(ph(t, T.toSeed[0] + 0.5, T.toSeed[1] - 0.4)));
    if (!this._bloomFx && t > T.bloom[0] + 0.3) {
      this._bloomFx = true;
      this.sparkles.emit(this.head.getWorldPosition(_p), 40, { spread: 0.02, speed: 0.08, up: 0.04, life: 1.3, color: [1, 0.8, 0.2] });
    }
    // seeds appear inside the closing head, then open into the clock
    this.bundle = easeOut(ph(t, T.toSeed[0] + 0.5, T.toSeed[0] + 1.3));
    this.openness = ph(t, T.toSeed[0] + 1.2, T.toSeed[1]);
    this.recept.visible = this.bundle > 0.5;
    this._writeHeadSeeds();
    if (!this.ready && t > T.ready) this.ready = true;
    // gentle sway
    const sw = Math.min(1, sy);
    this.dand.rotation.set(Math.cos(t * 0.9) * 0.012 * sw, 0, Math.sin(t * 1.3) * 0.02 * sw);
  }

  /** detach up to `count` seeds, favouring those facing the blower. Returns indices. */
  release(count, towardCam) {
    const out = [];
    if (count <= 0) return out;
    const cand = [];
    const d = new THREE.Vector3();
    const m = new THREE.Matrix4();
    for (let i = 0; i < this.n; i++) {
      if (!this.attached[i]) continue;
      this.seedWorld(i, m, d);
      cand.push([d.dot(towardCam) + Math.random() * 0.9, i]);
    }
    cand.sort((a, b) => b[0] - a[0]);
    for (let k = 0; k < Math.min(count, cand.length); k++) out.push(cand[k][1]);
    return out;
  }

  remaining() { return this.attached.filter(Boolean).length; }
}

// ---------------------------------------------------------------- flying seeds
const tmpV = new THREE.Vector3();
const tmpQ = new THREE.Quaternion();
const tmpE = new THREE.Euler();

export class Flyers {
  constructor(parts, capacity = 700) {
    this.set = new SeedSet(parts, capacity);
    this.items = [];
    this.capacity = capacity;
    this.mat = new THREE.Matrix4();
    this.scale = 1;
  }

  add(matrix, vel, { scale = 1, ambient = false } = {}) {
    if (this.items.length >= this.capacity) return;
    const p = new THREE.Vector3(), q = new THREE.Quaternion(), s = new THREE.Vector3();
    matrix.decompose(p, q, s);
    this.items.push({
      p, q, s: s.x * scale, v: vel.clone(), age: 0, ambient,
      spin: (Math.random() - 0.5) * 2.5, ph: Math.random() * 100, wob: 0.3 + Math.random() * 0.4,
      grow: ambient ? 0 : 1,
    });
  }

  update(dt, t, center, opts = {}) {
    const { swirl = 0.35, radius = 3.2, floor = -1.3, ceil = 1.4 } = opts;
    for (const it of this.items) {
      it.age += dt;
      const p = it.p, v = it.v;
      // smooth pseudo-curl wind field
      const ph = it.ph;
      const wx = Math.sin(p.y * 1.7 + t * 0.6 + ph) * 0.18 + Math.cos(p.z * 1.3 - t * 0.4) * 0.12;
      const wy = Math.sin(p.x * 1.1 + t * 0.5 + ph * 0.3) * 0.08 + 0.015;
      const wz = Math.cos(p.x * 1.5 + t * 0.45 + ph) * 0.18 + Math.sin(p.y * 1.2 + t * 0.3) * 0.12;
      // swirl around the viewer so the seeds fly all around the room
      const dx = p.x - center.x, dz = p.z - center.z;
      const r = Math.hypot(dx, dz) + 1e-4;
      const tx = -dz / r * swirl, tz = dx / r * swirl;
      // keep within the room
      const pull = Math.max(0, r - radius) * 0.6;
      const ax = wx + tx - dx / r * pull;
      const az = wz + tz - dz / r * pull;
      let ay = wy - 0.06; // light gravity, the pappus keeps them afloat
      const rel = p.y - center.y;
      if (rel < floor) ay += (floor - rel) * 1.5;
      if (rel > ceil) ay -= (rel - ceil) * 1.0;
      const drag = it.age < 0.8 ? 1.4 : 2.2;
      v.x += (ax - v.x * drag * 0.5) * dt * 1.6;
      v.y += (ay - v.y * drag * 0.6) * dt * 1.6;
      v.z += (az - v.z * drag * 0.5) * dt * 1.6;
      p.addScaledVector(v, dt);
      // orientation: pappus up, tilting with the breeze, spinning slowly
      tmpE.set(
        Math.sin(t * 1.7 + ph) * it.wob * 0.35 + v.z * 0.8,
        it.age * it.spin,
        Math.cos(t * 1.3 + ph) * it.wob * 0.35 - v.x * 0.8,
      );
      tmpQ.setFromEuler(tmpE);
      it.q.slerp(tmpQ, Math.min(1, dt * (it.age < 1 ? 1.2 : 2.5)));
      if (it.ambient) it.grow = Math.min(1, it.grow + dt * 0.5);
    }
    let i = 0;
    for (const it of this.items) {
      tmpV.setScalar(it.s * it.grow * (it.ambient ? 1 : 1.3 + 2.2 * Math.min(1, it.age / 3)));
      this.mat.compose(it.p, it.q, tmpV);
      this.set.setMatrixAt(i++, this.mat);
    }
    this.set.count = i;
    this.set.commit();
  }

  clear() { this.items.length = 0; this.set.count = 0; }
}
