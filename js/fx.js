// Small visual / audio effects: golden sparkles and a soft chime.
import * as THREE from 'three';

function dotTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const g = c.getContext('2d');
  const grd = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  grd.addColorStop(0, 'rgba(255,255,255,1)');
  grd.addColorStop(0.25, 'rgba(255,240,190,0.8)');
  grd.addColorStop(1, 'rgba(255,220,120,0)');
  g.fillStyle = grd;
  g.fillRect(0, 0, 64, 64);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

export class Sparkles {
  constructor(max = 400) {
    this.max = max;
    this.pos = new Float32Array(max * 3);
    this.col = new Float32Array(max * 3);
    this.vel = new Float32Array(max * 3);
    this.life = new Float32Array(max);
    this.age = new Float32Array(max).fill(1e9);
    for (let i = 0; i < max; i++) this.pos[i * 3 + 1] = -1e5;
    this.base = new Float32Array(max * 3);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(this.pos, 3));
    geo.setAttribute('color', new THREE.BufferAttribute(this.col, 3));
    this.points = new THREE.Points(geo, new THREE.PointsMaterial({
      size: 0.012, map: dotTexture(), vertexColors: true, transparent: true, depthWrite: false,
      sizeAttenuation: true, toneMapped: false,
      // add light only; never touch the canvas alpha (otherwise faded sparks
      // leave dark specks over the camera picture)
      blending: THREE.CustomBlending, blendEquation: THREE.AddEquation,
      blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.OneFactor,
      blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor,
    }));
    this.points.frustumCulled = false;
    this.i = 0;
  }

  emit(center, n, { spread = 0.03, speed = 0.08, up = 0.05, life = 1.2, color = [1, 0.85, 0.45] } = {}) {
    for (let k = 0; k < n; k++) {
      const i = this.i = (this.i + 1) % this.max;
      const a = Math.random() * Math.PI * 2, r = Math.random() * spread;
      this.pos[i * 3] = center.x + Math.cos(a) * r;
      this.pos[i * 3 + 1] = center.y + Math.random() * spread * 0.5;
      this.pos[i * 3 + 2] = center.z + Math.sin(a) * r;
      this.vel[i * 3] = Math.cos(a) * speed * Math.random();
      this.vel[i * 3 + 1] = up * (0.5 + Math.random());
      this.vel[i * 3 + 2] = Math.sin(a) * speed * Math.random();
      this.life[i] = life * (0.6 + Math.random() * 0.8);
      this.age[i] = 0;
      const w = 0.7 + Math.random() * 0.3;
      this.base[i * 3] = color[0] * w;
      this.base[i * 3 + 1] = color[1] * w;
      this.base[i * 3 + 2] = color[2] * w;
    }
  }

  update(dt) {
    for (let i = 0; i < this.max; i++) {
      const a = (this.age[i] += dt);
      const L = this.life[i];
      if (a > L) {
        this.col[i * 3] = this.col[i * 3 + 1] = this.col[i * 3 + 2] = 0;
        this.pos[i * 3 + 1] = -1e5; // park dead sparks far away
        continue;
      }
      this.pos[i * 3] += this.vel[i * 3] * dt;
      this.pos[i * 3 + 1] += this.vel[i * 3 + 1] * dt;
      this.pos[i * 3 + 2] += this.vel[i * 3 + 2] * dt;
      this.vel[i * 3 + 1] -= 0.02 * dt;
      const tw = 0.6 + 0.4 * Math.sin(a * 25 + i);
      const f = Math.sin(Math.PI * Math.min(1, a / L)) * tw;
      this.col[i * 3] = this.base[i * 3] * f;
      this.col[i * 3 + 1] = this.base[i * 3 + 1] * f;
      this.col[i * 3 + 2] = this.base[i * 3 + 2] * f;
    }
    this.points.geometry.attributes.position.needsUpdate = true;
    this.points.geometry.attributes.color.needsUpdate = true;
  }
}

let actx = null;
export function audio() {
  if (!actx) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (AC) actx = new AC();
  }
  if (actx && actx.state === 'suspended') actx.resume();
  return actx;
}

export function chime(notes = [880, 1318.5, 1760], gap = 0.09, vol = 0.12) {
  const ctx = audio();
  if (!ctx) return;
  const t0 = ctx.currentTime + 0.02;
  notes.forEach((f, k) => {
    const o = ctx.createOscillator();
    const o2 = ctx.createOscillator();
    const g = ctx.createGain();
    o.type = 'sine';
    o2.type = 'sine';
    o.frequency.value = f;
    o2.frequency.value = f * 2.01;
    const t = t0 + k * gap;
    g.gain.setValueAtTime(0, t);
    g.gain.linearRampToValueAtTime(vol, t + 0.01);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 1.6);
    const g2 = ctx.createGain();
    g2.gain.value = 0.25;
    o.connect(g);
    o2.connect(g2).connect(g);
    g.connect(ctx.destination);
    o.start(t); o2.start(t);
    o.stop(t + 1.7); o2.stop(t + 1.7);
  });
}

// soft breeze for the dream meadow (filtered noise)
export function breeze(on) {
  const ctx = audio();
  if (!ctx) return;
  if (on && !breeze.node) {
    const len = ctx.sampleRate * 2;
    const buf = ctx.createBuffer(1, len, ctx.sampleRate);
    const d = buf.getChannelData(0);
    let b = 0;
    for (let i = 0; i < len; i++) { b = 0.985 * b + 0.015 * (Math.random() * 2 - 1); d[i] = b * 6; }
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.loop = true;
    const f = ctx.createBiquadFilter();
    f.type = 'lowpass';
    f.frequency.value = 700;
    const g = ctx.createGain();
    g.gain.value = 0;
    g.gain.linearRampToValueAtTime(0.35, ctx.currentTime + 4);
    const lfo = ctx.createOscillator();
    lfo.frequency.value = 0.13;
    const lg = ctx.createGain();
    lg.gain.value = 300;
    lfo.connect(lg).connect(f.frequency);
    src.connect(f).connect(g).connect(ctx.destination);
    src.start();
    lfo.start();
    breeze.node = { src, g, lfo };
  } else if (!on && breeze.node) {
    const { src, g, lfo } = breeze.node;
    g.gain.linearRampToValueAtTime(0, ctx.currentTime + 1);
    setTimeout(() => { try { src.stop(); lfo.stop(); } catch (_) {} }, 1200);
    breeze.node = null;
  }
}
