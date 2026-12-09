// Sunflower life cycle (seed → sprout → tall plant → bud → bloom), the head that turns to
// follow a sun you make with your fingers, and the sun itself.
import * as THREE from 'three';

const clamp01 = (x) => Math.min(1, Math.max(0, x));
const ph = (t, a, b) => clamp01((t - a) / (b - a));
const easeIO = (x) => x * x * (3 - 2 * x);
const easeOut = (x) => 1 - Math.pow(1 - x, 3);

function setMorph(obj, name, v) {
  obj.traverse((m) => {
    if (m.morphTargetDictionary && name in m.morphTargetDictionary) m.morphTargetInfluences[m.morphTargetDictionary[name]] = v;
  });
}

const ALPHA = ['SfPetal', 'SfBract', 'SfLeaf', 'Cotyledon'];
export function fixSunflowerMaterials(root) {
  root.traverse((o) => {
    if (!o.isMesh) return;
    for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
      m.side = THREE.DoubleSide;
      if (ALPHA.includes(m.name)) {
        m.transparent = false;
        m.depthWrite = true;
        m.alphaTest = 0.5;
        m.alphaToCoverage = true;
      }
      if (m.name === 'SfPetal') {
        m.emissive = new THREE.Color(0x402000);
        m.emissiveMap = m.map;
      }
    }
  });
}

export const SF_SCALE = 0.22;
const T = { seedLand: 1.8, sink: [2.6, 3.6], sprout: [3.3, 6.6], stem: [6.0, 14.0], bloom: [14.2, 17.0], ready: 17.2 };

const _p = new THREE.Vector3();
const _q = new THREE.Quaternion();
const _v = new THREE.Vector3();
const _c = new THREE.Vector3();
const UP = new THREE.Vector3(0, 1, 0);

export class SunflowerPlant {
  constructor(assets, sparkles) {
    this.kind = 'sunflower';
    this.sparkles = sparkles;
    this.root = new THREE.Group();
    this.root.scale.setScalar(SF_SCALE);
    this.t = 0;
    this.ready = false;

    this.seed = assets.sfSeed.clone(true);
    this.seed.scale.setScalar(0.0001);
    this.root.add(this.seed);
    this.sprout = assets.sfSprout.clone(true);
    this.sprout.scale.setScalar(0.0001);
    this.root.add(this.sprout);

    this.plant = assets.sunflower.clone(true);
    this.root.add(this.plant);
    const g = (n) => this.plant.getObjectByName(n);
    this.stem = g('Stem');
    this.head = g('Head');
    this.petals = g('Petals');
    this.bracts = g('Bracts');
    this.disc = g('Disc');
    this.leaves = [];
    for (let i = 0; i < 16; i++) {
      const l = g('Leaf_' + i);
      if (l) { this.leaves.push({ o: l, y: l.position.y, p: l.position.clone() }); l.scale.setScalar(0.0001); }
    }
    this.tip0 = this.head.position.clone();
    this.H = this.tip0.y;
    this.baseQ = this.head.quaternion.clone();
    this.lookQ = this.baseQ.clone();
    this.stem.scale.set(1, 0.0001, 1);
    this.head.scale.setScalar(0.0001);
    setMorph(this.petals, 'Closed', 1);
    setMorph(this.bracts, 'Closed', 1);
    this.sunWorld = null; // set when there is a sun to follow
    this.viewer = null; // camera position (world)
    this.turn = 0;
  }

  hint() {
    const t = this.t;
    if (t < T.sink[0]) return 'ひまわりの種がやってきた…';
    if (t < T.sprout[0] + 1) return '種が手のひらに根づいていく…';
    if (t < T.stem[0] + 1) return '芽が出た！🌱';
    if (t < T.bloom[0] - 2) return 'ぐんぐん伸びてる…';
    if (t < T.bloom[0]) return '大きなつぼみ！';
    if (t < T.ready) return 'ひまわりが咲いた！🌻';
    return null;
  }

  update(dt) {
    const t = (this.t += dt);
    // seed
    if (t < T.sink[1] + 0.1) {
      const land = easeOut(ph(t, 0, T.seedLand));
      const sink = easeIO(ph(t, T.sink[0], T.sink[1]));
      this.seed.position.set(Math.sin(t * 2.2) * 0.02 * (1 - land), 0.2 * (1 - land) + 0.003 - sink * 0.008, 0);
      this.seed.rotation.set(Math.PI / 2 * land, t * 1.5 * (1 - land), (1 - land) * Math.sin(t * 4) * 0.6);
      this.seed.scale.setScalar(Math.max(0.0001, 1.8 * easeOut(ph(t, 0, 0.5)) * (1 - sink)));
      if (t > 0.2 && t < T.seedLand && Math.random() < 0.5) this.sparkles.emit(this.seed.getWorldPosition(_p), 1, { life: 0.8, spread: 0.01, up: 0.02 });
      if (!this._burst && t > (T.sink[0] + T.sink[1]) / 2) {
        this._burst = true;
        this.sparkles.emit(this.root.getWorldPosition(_p), 60, { spread: 0.02, speed: 0.12, up: 0.08, life: 1.4 });
      }
    } else this.seed.visible = false;
    // sprout
    const sp = easeOut(ph(t, T.sprout[0], T.sprout[1]));
    const fade = easeIO(ph(t, T.stem[0] + 0.8, T.stem[0] + 2.4));
    this.sprout.scale.setScalar(Math.max(0.0001, (0.15 + 1.2 * sp) * (1 - fade) * (t > T.sprout[0] ? 1 : 0)));
    // stem rises; leaves unfold as the stem passes them
    const sy = easeIO(ph(t, T.stem[0], T.stem[1]));
    const grow = t > T.stem[0];
    this.stem.scale.set(0.6 + 0.4 * sy, grow ? Math.max(0.0001, sy) : 0.0001, 0.6 + 0.4 * sy);
    const top = this.H * sy;
    for (const l of this.leaves) {
      const k = easeOut(clamp01((top - l.y) / (this.H * 0.25)));
      l.o.position.set(l.p.x * sy, l.y * sy, l.p.z * sy);
      l.o.scale.setScalar(Math.max(0.0001, k * (0.6 + 0.4 * sy)));
    }
    this.head.position.set(this.tip0.x * sy, this.tip0.y * sy, this.tip0.z * sy);
    const bloom = easeIO(ph(t, T.bloom[0], T.bloom[1]));
    this.head.scale.setScalar(grow ? 0.25 + 0.75 * easeOut(ph(t, T.stem[0] + 2, T.bloom[1])) : 0.0001);
    setMorph(this.petals, 'Closed', 1 - bloom);
    setMorph(this.bracts, 'Closed', 1 - bloom);
    this.disc.scale.setScalar(0.5 + 0.5 * bloom);
    if (!this._bloomFx && t > T.bloom[0] + 0.6) {
      this._bloomFx = true;
      this.sparkles.emit(this.head.getWorldPosition(_p), 50, { spread: 0.04, speed: 0.1, up: 0.05, life: 1.5, color: [1, 0.75, 0.2] });
    }
    if (!this.ready && t > T.ready) this.ready = true;

    // follow the sun (heliotropism), slowly
    if (this.sunWorld && this.ready) {
      this.plant.updateMatrixWorld(true);
      const parent = this.head.parent;
      _v.copy(this.sunWorld);
      parent.worldToLocal(_v);
      _v.sub(this.head.position);
      if (this.viewer) {
        // depth from a phone camera is rough: mostly follow the sun across the screen (left/right/up),
        // so the flower never ends up turning its face away from you
        _c.copy(this.viewer);
        parent.worldToLocal(_c);
        _c.sub(this.head.position).normalize();
        _v.addScaledVector(_c, -0.8 * _v.dot(_c));
      }
      _v.normalize();
      const n0 = UP.clone().applyQuaternion(this.baseQ);
      // limit how far the head can bend
      const ang = n0.angleTo(_v);
      const max = THREE.MathUtils.degToRad(55);
      if (ang > max) _v.copy(n0.clone().lerp(_v, max / ang)).normalize();
      _q.setFromUnitVectors(n0, _v).multiply(this.baseQ);
      this.lookQ.slerp(_q, Math.min(1, dt * 0.9));
    }
    this.head.quaternion.copy(this.lookQ);
    const sw = Math.min(1, sy);
    this.plant.rotation.set(Math.cos(t * 0.8) * 0.01 * sw, 0, Math.sin(t * 1.1) * 0.015 * sw);
  }

  headWorld(out) { return this.head.getWorldPosition(out); }
}

// ---------------------------------------------------------------- the sun
const sunVS = /* glsl */ `
varying vec3 vN; varying vec3 vP; varying vec3 vV;
void main() {
  vN = normalize(normalMatrix * normal);
  vP = position;
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  vV = normalize(-mv.xyz);
  gl_Position = projectionMatrix * mv;
}`;
const sunFS = /* glsl */ `
uniform float uTime; uniform float uAlpha;
varying vec3 vN; varying vec3 vP; varying vec3 vV;
float h(vec3 p){ return fract(sin(dot(p, vec3(127.1,311.7,74.7)))*43758.5453); }
float n3(vec3 p){ vec3 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(mix(h(i),h(i+vec3(1,0,0)),f.x),mix(h(i+vec3(0,1,0)),h(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(h(i+vec3(0,0,1)),h(i+vec3(1,0,1)),f.x),mix(h(i+vec3(0,1,1)),h(i+vec3(1,1,1)),f.x),f.y),f.z); }
void main() {
  vec3 p = normalize(vP) * 6.0;
  float g = n3(p + uTime * 0.6) * 0.5 + n3(p * 2.1 - uTime * 0.9) * 0.3 + n3(p * 4.3 + uTime * 1.3) * 0.2;
  float limb = pow(max(dot(vN, vV), 0.0), 0.45);
  vec3 col = mix(vec3(1.0, 0.45, 0.05), vec3(1.0, 0.92, 0.55), g) * (0.55 + 0.75 * limb);
  gl_FragColor = vec4(col * 1.6, uAlpha);
}`;

function glowTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const g = c.getContext('2d');
  const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grd.addColorStop(0, 'rgba(255,240,180,1)');
  grd.addColorStop(0.25, 'rgba(255,190,80,0.55)');
  grd.addColorStop(0.6, 'rgba(255,140,40,0.15)');
  grd.addColorStop(1, 'rgba(255,120,20,0)');
  g.fillStyle = grd;
  g.fillRect(0, 0, 128, 128);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

const additiveNoAlpha = {
  blending: THREE.CustomBlending, blendEquation: THREE.AddEquation,
  blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.OneFactor,
  blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor,
};

export class Sun {
  constructor() {
    this.group = new THREE.Group();
    this.mat = new THREE.ShaderMaterial({
      uniforms: { uTime: { value: 0 }, uAlpha: { value: 1 } },
      vertexShader: sunVS, fragmentShader: sunFS, transparent: true, toneMapped: false,
    });
    this.ball = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 24), this.mat);
    this.glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTexture(), depthWrite: false, toneMapped: false, ...additiveNoAlpha }));
    this.glow.scale.setScalar(5);
    this.light = new THREE.PointLight(0xffc070, 0, 2.5, 1.2);
    this.group.add(this.glow, this.ball, this.light);
    // the scanning ring shown while the finger circle is recognised
    this.scanMat = new THREE.MeshBasicMaterial({ color: 0xffe9a0, transparent: true, opacity: 0, depthWrite: false, toneMapped: false, ...additiveNoAlpha });
    this.scan = new THREE.Mesh(new THREE.TorusGeometry(1, 0.06, 8, 64, Math.PI * 1.6), this.scanMat);
    this.size = 0; // world radius
    this.target = 0.022;
    this.group.visible = false;
    this.vel = null;
    this.t = 0;
  }

  update(dt, camera) {
    this.t += dt;
    this.mat.uniforms.uTime.value = this.t;
    this.size += (this.target - this.size) * Math.min(1, dt * 3);
    this.ball.scale.setScalar(Math.max(1e-4, this.size));
    this.glow.scale.setScalar(Math.max(1e-4, this.size * (5.5 + Math.sin(this.t * 3) * 0.4)));
    this.light.intensity = this.size * 14;
    if (this.vel) {
      this.group.position.addScaledVector(this.vel, dt);
      this.vel.multiplyScalar(Math.pow(0.985, dt * 60));
      this.vel.y += 0.6 * dt; // it keeps rising into the sky
    }
    this.scan.quaternion.copy(camera.quaternion);
    this.scan.rotation.z += 0; // keep facing the camera
    this.scan.rotateZ(this.t * 4);
  }
}
