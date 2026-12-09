import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { HandTracker } from './hand.js';
import { Voice } from './voice.js';
import { BreathDetector } from './breath.js';
import { OrientationCamera } from './orientation.js';
import { Sparkles, chime, audio, breeze } from './fx.js';
import { Plant, Flyers, fixMaterials, seedParts } from './plant.js';
import { Meadow } from './meadow.js';
import { SunflowerPlant, Sun, fixSunflowerMaterials } from './sunflower.js';

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const DEBUG = params.has('debug');
const DEMO = params.has('demo');

const PALM_M = 0.085; // real wrist→middle knuckle length (m)
const CAM_FOV_LONG = 66; // degrees across the long side of a typical phone camera frame
const SUN_U = 0.15; // horizontal position of the sun in the panorama (0..1), set by the build
const SF_SUN_U = 0.667; // the summer sky (sun_rotation 150°)
const SF_SUN_ELEV = 0.63; // 36°

// ---------------------------------------------------------------- renderer & scene
const video = $('cam');
const canvas = $('gl');
const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.NeutralToneMapping;
renderer.toneMappingExposure = 1.0;
renderer.setClearColor(0x000000, 0);
renderer.xr.enabled = true;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(60, 1, 0.01, 200);
scene.add(camera);
const pmrem = new THREE.PMREMGenerator(renderer);
const roomEnv = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environment = roomEnv;
scene.environmentIntensity = 0.75;

const hemi = new THREE.HemisphereLight(0xfff6e8, 0x4a3b28, 1.0);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xfff0dc, 1.8);
sun.position.set(0.4, 1, 0.5);
scene.add(sun, sun.target);

const sparkles = new Sparkles(500);
scene.add(sparkles.points);

const orient = new OrientationCamera(camera, canvas);
if (DEMO) orient.pitch = 0.5;

// soft contact shadow under the plant
function shadowTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const g = c.getContext('2d');
  const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grd.addColorStop(0, 'rgba(0,0,0,0.55)');
  grd.addColorStop(0.5, 'rgba(0,0,0,0.25)');
  grd.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = grd;
  g.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}
const contact = new THREE.Mesh(
  new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2),
  new THREE.MeshBasicMaterial({ map: shadowTexture(), transparent: true, depthWrite: false, toneMapped: false }),
);
contact.renderOrder = -1;

// anchor = where the palm is, upright in the world
const anchor = new THREE.Group();
scene.add(anchor);
anchor.visible = false;

// ---------------------------------------------------------------- state
let assets = null;
let plant = null;
let flyers = null;
let ambient = null;
let meadow = null;
let dreamEnv = null;
let sfMeadow = null;
let sfDreamEnv = null;
let sfAssets = null;
let sfLoading = null;
let flower = 'dandelion'; // which flower the current story is about
let sunObj = null; // the sun you make with your fingers
let ringHold = 0;
let ringHand = null;
let sunHeld = false;
const handTrail = [];
let xrSession = null;
const walk = new THREE.Vector3(); // walking offset in the dream (non-XR)
const EYE = 1.45;
let state = 'idle'; // idle | growing | ready | blown | sun | thrown | dream
let stateT = 0;
let hand = null;
let hands = [];
let lastHandSeen = -1e9;
let mirror = false;
let facing = 'environment';
let view = { w: 1, h: 1, vw: 1280, vh: 720, scale: 1, ox: 0, oy: 0 };
let fDisp = 800;
let buttonBlow = 0;
let btnBlowHeld = false;
let dream = 0; // 0..1 transition
let blownAt = 0;
let started = false;
const hintEl = $('hint');
let hintOverride = null;
let hintOverrideUntil = 0;

function setHint(text, ms = 0) {
  if (ms) {
    hintOverride = text;
    hintOverrideUntil = performance.now() + ms;
  } else if (performance.now() > hintOverrideUntil) {
    if (hintEl.textContent !== (text || '')) hintEl.textContent = text || '';
  }
  if (ms) hintEl.textContent = text;
}

// ---------------------------------------------------------------- loading
const loadInfo = $('loadInfo');
const startBtn = $('btnStart');
const tracker = new HandTracker();

async function loadAssets() {
  const loader = new GLTFLoader();
  const files = ['assets/seed.glb', 'assets/sprout.glb', 'assets/dandelion.glb'];
  let done = 0;
  const gl = await Promise.all(files.map((f) => loader.loadAsync(f).then((g) => {
    done++;
    loadInfo.textContent = `3Dモデル ${done}/${files.length}`;
    return g;
  })));
  gl.forEach((g) => fixMaterials(g.scene));
  const seedScene = gl[0].scene;
  return { seed: seedScene, sprout: gl[1].scene, dandelion: gl[2].scene, seedParts: seedParts(seedScene) };
}

async function loadMeadow() {
  try {
    const tl = new THREE.TextureLoader();
    const [gltf, billboards, ground, sky] = await Promise.all([
      new GLTFLoader().loadAsync('assets/meadow.glb'),
      tl.loadAsync('assets/billboards.png'), tl.loadAsync('assets/ground.jpg'), tl.loadAsync('assets/sky.jpg'),
    ]);
    meadow = new Meadow({ gltf, billboards, ground, sky });
    dreamEnv = pmrem.fromEquirectangular(sky).texture;
    sun.position.set(Math.cos(SUN_U * Math.PI * 2), 0.35, Math.sin(SUN_U * Math.PI * 2));
  } catch (e) {
    console.warn('meadow failed', e);
  }
}

async function loadSunflower() {
  if (sfLoading) return sfLoading;
  sfLoading = (async () => {
    const loader = new GLTFLoader();
    const [seed, sprout, plantG] = await Promise.all(['assets/sf_seed.glb', 'assets/sf_sprout.glb', 'assets/sunflower.glb'].map((f) => loader.loadAsync(f)));
    for (const g of [seed, sprout, plantG]) fixSunflowerMaterials(g.scene);
    sfAssets = { sfSeed: seed.scene, sfSprout: sprout.scene, sunflower: plantG.scene };
    const warm = new SunflowerPlant(sfAssets, sparkles);
    warm.update(20);
    scene.add(warm.root);
    renderer.compile(scene, camera);
    scene.remove(warm.root);
    return sfAssets;
  })();
  sfLoading.catch((e) => { console.warn('sunflower failed', e); sfLoading = null; });
  return sfLoading;
}

async function loadSunMeadow() {
  try {
    const tl = new THREE.TextureLoader();
    const [gltf, grass, billboards, ground, sky] = await Promise.all([
      new GLTFLoader().loadAsync('assets/sf_meadow.glb'), new GLTFLoader().loadAsync('assets/meadow.glb'),
      tl.loadAsync('assets/sf_billboards.png'), tl.loadAsync('assets/ground.jpg'), tl.loadAsync('assets/sunsky.jpg'),
    ]);
    sfMeadow = new Meadow({ gltf, grassGltf: grass, billboards, ground, sky, species: 'sunflower', sunU: SF_SUN_U, sunElev: SF_SUN_ELEV });
    sfDreamEnv = pmrem.fromEquirectangular(sky).texture;
  } catch (e) {
    console.warn('sunflower meadow failed', e);
  }
}

async function boot() {
  try {
    assets = await loadAssets();
    flyers = new Flyers(assets.seedParts, 260);
    ambient = new Flyers(assets.seedParts, 420);
    scene.add(flyers.set.group, ambient.set.group);
    // compile shaders up-front to avoid a hitch when the seed appears
    const warm = new Plant(assets, sparkles);
    warm.update(20);
    scene.add(warm.root);
    renderer.compile(scene, camera);
    scene.remove(warm.root);
  } catch (e) {
    console.error(e);
    loadInfo.textContent = '3Dモデルの読み込みに失敗しました。再読み込みしてください。';
    return;
  }
  startBtn.disabled = false;
  startBtn.textContent = 'はじめる';
  loadInfo.textContent = '';
  loadMeadow().then(() => loadSunflower()).then(() => loadSunMeadow()).catch(() => {});
  tracker.init().catch((e) => {
    console.warn('hand tracker failed', e);
    setHint('手の検出を読み込めませんでした。画面の中央にタンポポを出します', 4000);
  });
}
boot();

// ---------------------------------------------------------------- camera
async function startCamera() {
  if (DEMO) return false;
  if (video.srcObject) video.srcObject.getTracks().forEach((t) => t.stop());
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: facing }, width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false,
    });
    video.srcObject = stream;
    await video.play().catch(() => {});
    const s = stream.getVideoTracks()[0].getSettings();
    mirror = (s.facingMode || facing) === 'user';
    video.classList.toggle('mirror', mirror);
    $('debug').classList.toggle('mirror', mirror);
    return true;
  } catch (e) {
    console.warn(e);
    setHint('カメラを使えませんでした。ブラウザの設定でカメラを許可してください', 6000);
    return false;
  }
}

function layout() {
  const w = window.innerWidth, h = window.innerHeight;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  const vw = video.videoWidth || (w > h ? 1280 : 720);
  const vh = video.videoHeight || (w > h ? 720 : 1280);
  const scale = Math.max(w / vw, h / vh);
  const fVid = (Math.max(vw, vh) / 2) / Math.tan(THREE.MathUtils.degToRad(CAM_FOV_LONG / 2));
  fDisp = fVid * scale;
  camera.fov = THREE.MathUtils.radToDeg(2 * Math.atan((h / 2) / fDisp));
  camera.updateProjectionMatrix();
  view = { w, h, vw, vh, scale, ox: (w - vw * scale) / 2, oy: (h - vh * scale) / 2 };
  const dbg = $('debug');
  dbg.width = w;
  dbg.height = h;
}
window.addEventListener('resize', layout);
video.addEventListener('loadedmetadata', layout);
layout();

// palm (normalised video coords) → point in camera space
function palmToCamera(h) {
  let sx = h.palm.x * view.vw * view.scale + view.ox;
  const sy = h.palm.y * view.vh * view.scale + view.oy;
  if (mirror) sx = view.w - sx;
  const px = h.size * view.scale;
  const z = THREE.MathUtils.clamp((fDisp * PALM_M) / Math.max(px, 1), 0.15, 1.3);
  return new THREE.Vector3(((sx - view.w / 2) / fDisp) * z, (-(sy - view.h / 2) / fDisp) * z, -z);
}

const _v = new THREE.Vector3();
const _v2 = new THREE.Vector3();
const anchorTarget = new THREE.Vector3();
let anchorInit = false;

function updateAnchor(dt, now) {
  let target = null;
  if (hand && state !== 'dream') {
    target = palmToCamera(hand);
    lastHandSeen = now;
  } else if (!anchorInit) {
    // no hand: put it in front of the camera, slightly below the centre
    target = new THREE.Vector3(0, -0.07, -0.38);
  }
  if (target) {
    camera.updateMatrixWorld();
    anchorTarget.copy(target).applyMatrix4(camera.matrixWorld);
    if (!anchorInit || anchor.position.distanceTo(anchorTarget) > 0.35) {
      anchor.position.copy(anchorTarget);
      anchorInit = true;
    } else {
      anchor.position.lerp(anchorTarget, 1 - Math.exp(-dt * 14));
    }
  }
  // face the viewer, stay upright
  camera.getWorldPosition(_v);
  const yaw = Math.atan2(_v.x - anchor.position.x, _v.z - anchor.position.z);
  anchor.rotation.set(0, yaw, 0);
}

// ---------------------------------------------------------------- the story
async function summon(source, which = 'dandelion') {
  if (!assets) return;
  audio();
  if (state === 'dream') exitDream();
  if (state !== 'idle') return;
  if (which === 'sunflower' && !sfAssets) {
    setHint('ひまわりを準備中… 🌻', 3000);
    state = 'loading';
    try { await loadSunflower(); } catch (e) { state = 'idle'; setHint('ひまわりを読み込めませんでした', 3000); return; }
    state = 'idle';
  }
  flower = which;
  if (plant) anchor.remove(plant.root);
  plant = which === 'sunflower' ? new SunflowerPlant(sfAssets, sparkles) : new Plant(assets, sparkles);
  anchor.add(plant.root);
  anchor.add(contact);
  contact.scale.setScalar(0.0001);
  anchor.visible = true;
  if (!hand) anchorInit = false;
  state = 'growing';
  stateT = 0;
  chime([784, 1175, 1568, 2093], 0.08, 0.09);
  if (navigator.vibrate) navigator.vibrate(30);
  if (source) setHint(`「${source}」が聞こえたよ ✨`, 1800);
  showRows();
}

function showRows() {
  const sf = flower === 'sunflower';
  $('blowRow').hidden = sf || !(state === 'ready' || state === 'blown');
  $('sunRow').hidden = !sf || !(state === 'ready' || state === 'sun');
  $('btnMakeSun').hidden = state !== 'ready';
  $('btnThrow').hidden = state !== 'sun';
  $('dreamRow').hidden = state !== 'dream';
  $('btnSummon').parentElement.hidden = state !== 'idle';
}

const camFwd = new THREE.Vector3();
const toCam = new THREE.Vector3();
const mWorld = new THREE.Matrix4();
const dirW = new THREE.Vector3();
let releaseAcc = 0;

function blowUpdate(dt, strength) {
  if (!plant || flower !== 'dandelion' || !(state === 'ready' || state === 'blown') || strength <= 0) return;
  releaseAcc += dt * strength * 260;
  const n = Math.floor(releaseAcc);
  if (n <= 0) return;
  releaseAcc -= n;
  camera.getWorldDirection(camFwd);
  plant.seedHead.updateMatrixWorld(true);
  camera.getWorldPosition(_v);
  toCam.copy(_v).sub(anchor.position).normalize();
  const idx = plant.release(n, toCam);
  for (const i of idx) {
    plant.seedWorld(i, mWorld, dirW);
    plant.attached[i] = false;
    const speed = 0.45 + 1.4 * strength * (0.6 + Math.random() * 0.6);
    const vel = camFwd.clone().multiplyScalar(speed)
      .addScaledVector(dirW, 0.35 + Math.random() * 0.3)
      .add(new THREE.Vector3((Math.random() - 0.5) * 0.5, 0.15 + Math.random() * 0.35, (Math.random() - 0.5) * 0.5));
    flyers.add(mWorld, vel, { scale: 1.0 });
  }
  if (state === 'ready') {
    state = 'blown';
    stateT = 0;
    blownAt = performance.now();
    chime([1046.5, 1318.5, 1568, 2093, 2637], 0.07, 0.08);
  }
}

// ---------------------------------------------------------------- the sun (sunflower story)
// point in camera space for a spot on the video, at a depth estimated from a hand's size
function videoToCamera(nx, ny, sizePx) {
  let sx = nx * view.vw * view.scale + view.ox;
  const sy = ny * view.vh * view.scale + view.oy;
  if (mirror) sx = view.w - sx;
  const z = THREE.MathUtils.clamp((fDisp * PALM_M) / Math.max(sizePx * view.scale, 1), 0.15, 1.3);
  return new THREE.Vector3(((sx - view.w / 2) / fDisp) * z, (-(sy - view.h / 2) / fDisp) * z, -z);
}

function ensureSun() {
  if (!sunObj) {
    sunObj = new Sun();
    scene.add(sunObj.group, sunObj.scan);
  }
  return sunObj;
}

function sunSpotFromButton(out) {
  // up and to the side of the flower, in front of the camera
  camera.updateMatrixWorld();
  const right = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion);
  camera.getWorldPosition(out);
  const toCam = out.sub(anchor.position);
  const dist = toCam.length();
  toCam.normalize();
  return out.copy(anchor.position).addScaledVector(right, Math.min(0.09, dist * 0.22)).addScaledVector(toCam, 0.07).add(new THREE.Vector3(0, 0.1, 0));
}

function makeSun(pos, radius = 0.024) {
  const s = ensureSun();
  s.group.position.copy(pos);
  s.group.visible = true;
  s.size = 0.0005;
  s.target = radius;
  s.vel = null;
  s.scanMat.opacity = 0;
  plant.sunWorld = s.group.position;
  plant.viewer = camera.position;
  state = 'sun';
  stateT = 0;
  sparkles.emit(pos, 70, { spread: 0.01, speed: 0.14, up: 0.02, life: 1.3, color: [1, 0.8, 0.3] });
  chime([523.25, 783.99, 1046.5, 1567.98], 0.1, 0.08);
  if (navigator.vibrate) navigator.vibrate([20, 40, 20]);
  setHint('太陽ができた！☀️ ひまわりがゆっくり太陽のほうを向くよ', 3500);
  showRows();
}

function throwSun(dir) {
  if (!sunObj || state !== 'sun') return;
  camera.updateMatrixWorld();
  const up = new THREE.Vector3(0, 1, 0);
  camera.getWorldDirection(camFwd);
  sunObj.vel = (dir || new THREE.Vector3()).clone().add(up.multiplyScalar(2.2)).addScaledVector(camFwd, 1.2);
  sunHeld = false;
  state = 'thrown';
  stateT = 0;
  chime([659.25, 880, 1174.66, 1567.98, 2093], 0.08, 0.08);
  if (navigator.vibrate) navigator.vibrate(40);
  setHint('ぽいっ！ ☀️', 2000);
  showRows();
}

const _sp = new THREE.Vector3();
function sunUpdate(dt, now) {
  if (flower !== 'sunflower' || !plant) return;
  // scanning a finger ring (OK sign) held up by the other hand
  if (state === 'ready' || state === 'sun') {
    const palmHand = hand;
    ringHand = hands.find((h) => h.ring && h !== palmHand) || (state === 'ready' ? hands.find((h) => h.ring) : null) || null;
  } else ringHand = null;
  const s = (state === 'ready' || state === 'sun') ? ensureSun() : sunObj;
  if (state === 'ready') {
    if (ringHand) {
      ringHold += dt;
      const p = videoToCamera(ringHand.ringCenter.x, ringHand.ringCenter.y, ringHand.size).applyMatrix4(camera.matrixWorld);
      s.scan.position.copy(p);
      const r = Math.max(0.012, (ringHand.ringSize * view.scale / fDisp) * -videoToCamera(0, 0, ringHand.size).z * 0.55);
      s.scan.scale.setScalar(r);
      s.scanMat.opacity = Math.min(0.9, ringHold * 2);
      setHint(ringHold < 1.2 ? 'まるを見つけた… スキャン中 ☀️' : '');
      if (ringHold > 1.3) { makeSun(p, THREE.MathUtils.clamp(r * 0.9, 0.015, 0.045)); sunHeld = true; }
    } else {
      ringHold = Math.max(0, ringHold - dt * 2);
      s.scanMat.opacity = Math.max(0, s.scanMat.opacity - dt * 3);
    }
  }
  if (state === 'sun') {
    s.scanMat.opacity = Math.max(0, s.scanMat.opacity - dt * 3);
    // the sun stays in the finger ring while you hold it
    const h = ringHand || (sunHeld ? nearestHand(s.group.position) : null);
    if (h) {
      const c = h.ring ? h.ringCenter : h.palm;
      const p = videoToCamera(c.x, c.y, h.size).applyMatrix4(camera.matrixWorld);
      s.group.position.lerp(p, 1 - Math.exp(-dt * 12));
      sunHeld = true;
      // throw: a quick upward flick of that hand
      handTrail.push({ t: now, y: c.y, x: c.x });
      while (handTrail.length && now - handTrail[0].t > 180) handTrail.shift();
      if (handTrail.length > 2 && stateT > 1.2) {
        const a = handTrail[0], b = handTrail[handTrail.length - 1];
        const vy = (b.y - a.y) / Math.max(0.03, (b.t - a.t) / 1000);
        if (vy < -1.4) {
          const vx = (b.x - a.x) / Math.max(0.03, (b.t - a.t) / 1000) * (mirror ? -1 : 1);
          camera.updateMatrixWorld();
          const side = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion).multiplyScalar(THREE.MathUtils.clamp(vx, -1, 1));
          handTrail.length = 0;
          throwSun(side);
        }
      }
    } else handTrail.length = 0;
    if (stateT > 2.5 && state === 'sun') setHint(hands.length ? '太陽を空へ「ぽい」っと投げて！ 手をすばやく上へ 🙌（または🙌ボタン）' : '🙌ボタンで太陽を空へ投げてね');
  }
  if (s && s.group.visible) s.update(dt, camera);
  if (state === 'thrown') {
    if (stateT > 2.4) enterDream();
  }
}

function nearestHand(worldPos) {
  if (!hands.length) return null;
  camera.updateMatrixWorld();
  _sp.copy(worldPos).applyMatrix4(camera.matrixWorldInverse);
  let best = null, bd = 0.12;
  for (const h of hands) {
    if (h === hand && hands.length > 1) continue;
    const c = h.ring ? h.ringCenter : h.palm;
    const p = videoToCamera(c.x, c.y, h.size);
    const d = p.distanceTo(_sp);
    if (d < bd) { bd = d; best = h; }
  }
  return best;
}

function clearSun() {
  if (!sunObj) return;
  sunObj.group.visible = false;
  sunObj.scanMat.opacity = 0;
  sunObj.vel = null;
  ringHold = 0;
  sunHeld = false;
}

function enterDream() {
  state = 'dream';
  stateT = 0;
  dream = 0;
  walk.set(0, 0, 0);
  const m = curMeadow();
  camera.getWorldPosition(_v);
  if (m) {
    m.show(scene, new THREE.Vector3(_v.x, _v.y - EYE, _v.z), dreamYaw(m));
    scene.fog = m.fog;
    if (flower === 'sunflower') sun.position.copy(m.sunDir).multiplyScalar(10);
  }
  if (flower === 'sunflower') {
    clearSun();
    sparkles.emit(_v.clone().add(new THREE.Vector3(0, 0.6, 0)), 120, { spread: 1.5, speed: 0.4, up: 0.3, life: 2.5, color: [1, 0.85, 0.4] });
  }
  breeze(true);
  chime([523.25, 659.25, 783.99, 1046.5, 1318.5], 0.16, 0.07);
  showRows();
  if (navigator.xr && navigator.xr.isSessionSupported) {
    navigator.xr.isSessionSupported('immersive-ar').then((ok) => { $('btnWalk').hidden = !ok; }).catch(() => {});
  }
}

// the sunflower field turns so the flowers face you (the sun is behind you)
function dreamYaw(m) {
  if (m.species !== 'sunflower') return 0;
  camera.getWorldDirection(camFwd);
  const want = Math.atan2(-camFwd.z, -camFwd.x);
  const have = Math.atan2(m.sunLocal.z, m.sunLocal.x);
  return have - want + 0.5; // a little to the side, so it is not straight behind
}

function curMeadow() { return flower === 'sunflower' ? sfMeadow : meadow; }

function exitDream() {
  if (xrSession) { xrSession.end().catch(() => {}); }
  state = 'idle';
  stateT = 0;
  dream = 0;
  if (meadow) meadow.hide(scene);
  if (sfMeadow) sfMeadow.hide(scene);
  clearSun();
  sun.position.set(Math.cos(SUN_U * Math.PI * 2), 0.35, Math.sin(SUN_U * Math.PI * 2));
  scene.fog = null;
  walk.set(0, 0, 0);
  camera.position.set(0, 0, 0);
  video.style.opacity = 1;
  scene.environment = roomEnv;
  flyers && flyers.clear();
  ambient && ambient.clear();
  if (plant) { anchor.remove(plant.root); plant = null; }
  anchor.remove(contact);
  anchor.visible = false;
  anchor.scale.setScalar(1);
  $('btnWalk').hidden = true;
  breeze(false);
  showRows();
}

// --- real walking with WebXR (phones with ARCore): get close to any dandelion
async function enterXR() {
  if (!navigator.xr || xrSession) return;
  try {
    const session = await navigator.xr.requestSession('immersive-ar', {
      requiredFeatures: ['local-floor'],
      optionalFeatures: ['dom-overlay'],
      domOverlay: { root: $('ui') },
    });
    renderer.xr.setReferenceSpaceType('local-floor');
    await renderer.xr.setSession(session);
    xrSession = session;
    video.style.opacity = 0;
    const m = curMeadow();
    if (m) m.show(scene, new THREE.Vector3(0, 0, 0), m.group.rotation.y);
    flyers.clear();
    setHint('歩いたり、しゃがんだりして近づいてみてね 🚶', 5000);
    session.addEventListener('end', () => {
      xrSession = null;
      const m = curMeadow();
      if (state === 'dream' && m) {
        camera.getWorldPosition(_v);
        m.show(scene, new THREE.Vector3(_v.x, _v.y - EYE, _v.z), m.group.rotation.y);
      }
    });
  } catch (e) {
    console.warn(e);
    setHint('この端末では歩いて近づくモードが使えません。画面を上下にドラッグすると前後に進めます', 4000);
  }
}

function spawnAmbient(n, center) {
  const m = new THREE.Matrix4();
  for (let i = 0; i < n; i++) {
    const r = 0.8 + Math.pow(Math.random(), 0.7) * 6;
    const a = Math.random() * Math.PI * 2;
    const p = new THREE.Vector3(center.x + Math.cos(a) * r, center.y - 0.6 + Math.random() * 2.2, center.z + Math.sin(a) * r);
    m.compose(p, new THREE.Quaternion(), new THREE.Vector3(1, 1, 1));
    ambient.add(m, new THREE.Vector3((Math.random() - 0.5) * 0.2, 0.02, (Math.random() - 0.5) * 0.2), { scale: 4 + Math.random() * 3.5, ambient: true });
  }
}

// ---------------------------------------------------------------- input
const voice = new Voice({
  onKeyword: (t, which) => summon(t.trim().slice(0, 12), which || 'dandelion'),
  onState: (s, t) => {
    if (s === 'heard' && t) setHint(`🎤 「${t}」`, 1500);
    if (s === 'error' && t !== 'aborted' && t !== 'no-speech') setHint('音声認識が使えませんでした。🌼ボタンを押してね', 3000);
    if (s === 'end') $('btnTalk').classList.remove('on');
  },
});
const breath = new BreathDetector();

function hold(el, down, up) {
  el.addEventListener('pointerdown', (e) => { e.preventDefault(); el.setPointerCapture(e.pointerId); el.classList.add('on'); down(e); });
  const end = (e) => { if (!el.classList.contains('on')) return; el.classList.remove('on'); up(e); };
  el.addEventListener('pointerup', end);
  el.addEventListener('pointercancel', end);
  el.addEventListener('contextmenu', (e) => e.preventDefault());
}

$('btnSummon').addEventListener('click', () => summon(null, 'dandelion'));
$('btnSunflower').addEventListener('click', () => summon(null, 'sunflower'));
$('btnMakeSun').addEventListener('click', () => {
  if (state !== 'ready' || flower !== 'sunflower') return;
  const p = sunSpotFromButton(new THREE.Vector3());
  camera.getWorldPosition(_v);
  makeSun(p, THREE.MathUtils.clamp(p.distanceTo(_v) * 0.055, 0.006, 0.024));
});
$('btnThrow').addEventListener('click', () => throwSun());
hold($('btnTalk'), () => {
  audio();
  if (!voice.supported) {
    setHint('このブラウザは音声認識に対応していません。🌼ボタンを押してね', 3500);
    return;
  }
  setHint('🎤 聞いています…「タンポポ」か「ひまわり」と言ってね', 4000);
  voice.start();
}, () => voice.stop());

hold($('btnBlow'), () => { btnBlowHeld = true; buttonBlow = Math.max(buttonBlow, 0.85); }, () => { btnBlowHeld = false; });
hold($('btnMicBlow'), async () => {
  try {
    await breath.start();
    $('meter').hidden = false;
    setHint('スマホのマイクに向かって「ふーっ」', 3000);
  } catch (e) {
    setHint('マイクを使えませんでした。🌬️ボタンを押してね', 3000);
  }
}, () => { breath.stop(); $('meter').hidden = true; });
$('btnAgain').addEventListener('click', () => { const f = flower; exitDream(); summon(null, f); });
$('btnBack').addEventListener('click', () => exitDream());
$('btnWalk').addEventListener('click', () => enterXR());
{
  let drag = null;
  canvas.addEventListener('pointerdown', (e) => { if (state === 'dream') drag = { x: e.clientX, y: e.clientY }; });
  window.addEventListener('pointerup', () => { drag = null; });
  window.addEventListener('pointermove', (e) => {
    if (!drag || state !== 'dream' || xrSession) return;
    const dy = e.clientY - drag.y, dx = e.clientX - drag.x;
    drag = { x: e.clientX, y: e.clientY };
    camera.getWorldDirection(camFwd);
    camFwd.y = 0;
    camFwd.normalize();
    walk.addScaledVector(camFwd, dy * 0.012);
    if (orient.has) walk.add(new THREE.Vector3(-camFwd.z, 0, camFwd.x).multiplyScalar(-dx * 0.008));
    walk.clampLength(0, 20);
  });
}
$('btnFlip').addEventListener('click', async () => {
  facing = facing === 'environment' ? 'user' : 'environment';
  await startCamera();
  layout();
});

let installEvt = null;
window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  installEvt = e;
  $('btnInstall').hidden = false;
});
$('btnInstall').addEventListener('click', async () => {
  if (!installEvt) return;
  installEvt.prompt();
  await installEvt.userChoice.catch(() => {});
  installEvt = null;
  $('btnInstall').hidden = true;
});

startBtn.addEventListener('click', async () => {
  startBtn.disabled = true;
  audio();
  await orient.enable();
  const ok = await startCamera();
  $('start').hidden = true;
  $('controls').hidden = false;
  $('btnFlip').hidden = !ok;
  try { await navigator.wakeLock?.request('screen'); } catch (_) {}
  layout();
  started = true;
  showRows();
});

// ---------------------------------------------------------------- light estimation from the camera image
const lightCanvas = document.createElement('canvas');
lightCanvas.width = lightCanvas.height = 8;
const lightCtx = lightCanvas.getContext('2d', { willReadFrequently: true });
let lightT = 0;
const camLight = new THREE.Color(1, 1, 1);
let camLum = 0.5;
function estimateLight() {
  if (video.readyState < 2) return;
  lightCtx.drawImage(video, 0, 0, 8, 8);
  const d = lightCtx.getImageData(0, 0, 8, 8).data;
  let r = 0, g = 0, b = 0;
  for (let i = 0; i < d.length; i += 4) { r += d[i]; g += d[i + 1]; b += d[i + 2]; }
  const n = d.length / 4;
  r /= n * 255; g /= n * 255; b /= n * 255;
  const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  camLum += (lum - camLum) * 0.3;
  const m = Math.max(r, g, b, 1e-3);
  camLight.setRGB(0.55 + 0.45 * r / m, 0.55 + 0.45 * g / m, 0.55 + 0.45 * b / m);
}

// ---------------------------------------------------------------- debug overlay
const dctx = $('debug').getContext('2d');
if (DEBUG) $('debug').hidden = false;
function drawDebug() {
  dctx.clearRect(0, 0, view.w, view.h);
  for (const h of hands) {
    dctx.fillStyle = h.ring ? '#fc0' : h === hand ? '#0f0' : '#0af';
    for (const p of h.points) {
      const x = p.x * view.vw * view.scale + view.ox;
      const y = p.y * view.vh * view.scale + view.oy;
      dctx.fillRect(x - 3, y - 3, 6, 6);
    }
  }
}

// ---------------------------------------------------------------- main loop
// the hand holding the flower: an open hand that is not making the ring, nearest to where the flower is
function pickPalm(list) {
  if (!list.length) return null;
  let cands = list.filter((h) => !h.ring);
  if (!cands.length) cands = (state === 'idle' || state === 'growing') ? list : [];
  if (!cands.length) return null;
  if (cands.length === 1 || !anchorInit) return cands.sort((a, b) => b.size - a.size)[0];
  camera.updateMatrixWorld();
  _sp.copy(anchor.position).applyMatrix4(camera.matrixWorldInverse);
  let best = cands[0], bd = 1e9;
  for (const h of cands) {
    const d = palmToCamera(h).distanceTo(_sp);
    if (d < bd) { bd = d; best = h; }
  }
  return best;
}

const clock = new THREE.Timer();
let fakeT = 0;
function viewPosition(out) {
  if (renderer.xr.isPresenting) return renderer.xr.getCamera().getWorldPosition(out);
  return camera.getWorldPosition(out);
}

function frame() {
  clock.update();
  const dt = Math.min(clock.getDelta(), 0.05);
  const now = performance.now();
  const t = clock.getElapsed();
  orient.dreamWalk = state === 'dream';
  orient.update();
  camera.position.copy(walk);
  camera.updateMatrixWorld();

  // hands
  if (started && state !== 'dream') {
    if (DEMO) {
      fakeT += dt;
      hand = { palm: { x: 0.5 + Math.sin(fakeT * 0.5) * 0.03, y: 0.68 }, size: 300 / view.scale, points: [], open: true };
      hands = [hand];
    } else {
      hands = tracker.ready ? tracker.detect(video, now) : [];
      hand = pickPalm(hands);
    }
  }
  if (DEBUG) drawDebug();

  // light from the camera picture
  if ((lightT += dt) > 0.4 && state !== 'dream') {
    lightT = 0;
    estimateLight();
  }
  if (state !== 'dream') {
    hemi.color.copy(camLight);
    hemi.intensity = 0.55 + 1.1 * camLum;
    sun.intensity = 0.8 + 2.0 * camLum;
    sun.color.copy(camLight).lerp(new THREE.Color(1, 0.96, 0.9), 0.5);
    renderer.toneMappingExposure = 0.9 + 0.35 * camLum;
  }

  updateAnchor(dt, now);
  stateT += dt;

  // story progression
  if (plant && (state === 'growing' || state === 'ready' || state === 'blown' || state === 'sun' || state === 'thrown')) {
    plant.update(dt);
    contact.scale.setScalar(0.02 + 0.09 * Math.min(1, plant.t / 9));
    if (state === 'growing') {
      const h = plant.hint();
      if (h) setHint(h);
      if (plant.ready) {
        state = 'ready';
        stateT = 0;
        chime([1318.5, 1568], 0.12, 0.06);
        showRows();
      }
    }
  }
  if (state === 'ready' && flower === 'dandelion') setHint('息を吹きかけて！🎤を押しながらスマホに「ふーっ」、または🌬️ボタン');
  if (state === 'ready' && flower === 'sunflower' && ringHold <= 0) setHint('もう片方の手の指で「まる」（OKサイン）を作ってカメラにかざしてね ☀️');
  sunUpdate(dt, now);

  // blowing
  const micStrength = breath.update(dt);
  if (!btnBlowHeld) buttonBlow = Math.max(0, buttonBlow - dt * 0.9);
  else buttonBlow = Math.min(1, buttonBlow + dt * 0.8);
  const strength = Math.max(micStrength, buttonBlow);
  $('meterBar').style.width = `${Math.round(Math.max(breath.level, micStrength) * 100)}%`;
  blowUpdate(dt, strength);

  viewPosition(_v2);
  if (state === 'blown') {
    setHint('わぁ…！ 綿毛が部屋いっぱいに');
    const left = plant.remaining();
    if ((left < plant.n * 0.15 && stateT > 3.5) || stateT > 9) {
      // blow the rest away with the last gust
      if (left > 0) blowUpdate(0.5, 1);
      if (stateT > 4.5 || left === 0) enterDream();
    }
  }
  if (flyers) flyers.update(dt, t, _v2, state === 'dream' ? { radius: 6, swirl: 0.25, floor: -0.9, ceil: 2.2 } : { radius: 3.2 });

  // dream transition
  if (state === 'dream') {
    dream = Math.min(1, dream + dt / 3.5);
    const e = dream * dream * (3 - 2 * dream);
    const m = curMeadow();
    if (m) m.update(dt, t, _v2, xrSession ? 1 : e);
    video.style.opacity = String(xrSession ? 0 : 1 - e);
    if (plant) {
      anchor.scale.setScalar(Math.max(0.0001, 1 - e));
      if (e >= 1) { anchor.visible = false; anchor.scale.setScalar(1); }
    }
    const sf = flower === 'sunflower';
    const env = sf ? sfDreamEnv : dreamEnv;
    if (env && e > 0.5 && scene.environment !== env) scene.environment = env;
    hemi.color.set(sf ? 0xf4f6ff : 0xfff0dc);
    hemi.groundColor.set(sf ? 0x6a7a2a : 0x5a7a32);
    hemi.intensity = sf ? 1.0 : 1.1;
    sun.color.set(sf ? 0xfff2d8 : 0xffdcae);
    sun.intensity = sf ? 3.0 : 2.6;
    renderer.toneMappingExposure = sf ? 1.0 : 1.05;
    if (!sf) {
      if (ambient.items.length < 380 && Math.random() < 0.6) spawnAmbient(3, _v2);
      ambient.update(dt, t, _v2, { radius: 7, swirl: 0.12, floor: -0.8, ceil: 2.5 });
    }
    const place = sf ? '夢のひまわり畑へようこそ 🌻' : '夢のタンポポ畑へようこそ 🌼';
    if (stateT > 2 && stateT < 9) setHint(orient.has ? place + ' 見回したり、画面を上下にドラッグして近づいてね' : place + ' ドラッグで見回し、上下で前後に歩けます');
    else if (stateT >= 9) setHint('');
  } else if (state === 'idle' && started) {
    if (!hand && !DEMO && tracker.ready) setHint('手のひらをカメラに映してね ✋');
    else if (!tracker.ready && !DEMO) setHint('手の検出を準備中… 🌼ボタンでも始められます');
    else setHint('「タンポポ」「ひまわり」と言うか、🌼🌻ボタンを押してね（🎤は押しながら話す）');
  } else if (state === 'growing' && !hand && !DEMO && now - lastHandSeen > 1500 && plant && plant.t > 3) {
    setHint('手のひらをカメラに映し続けてね ✋', 1200);
  }

  sparkles.update(dt);
  renderer.render(scene, camera);
}
renderer.setAnimationLoop(frame);

// ---------------------------------------------------------------- PWA
if ('serviceWorker' in navigator && location.protocol !== 'file:') {
  window.addEventListener('load', () => navigator.serviceWorker.register('sw.js').catch(() => {}));
}

// expose for testing
window.__tanpopo = { orient, get sfMeadow() { return sfMeadow; }, get sfReady() { return !!sfMeadow && !!sfAssets; }, makeSunBtn: () => $('btnMakeSun').click(), throwSun: () => throwSun(), get plant() { return plant; }, setHands: (h) => { hands = h; }, get meadow() { return meadow; }, summon, enterDream, get meadowReady() { return !!meadow; }, walk, get trackerReady() { return tracker.ready; }, get state() { return state; }, blow: (s = 1) => { buttonBlow = s; } };
