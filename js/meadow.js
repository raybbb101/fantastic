// The dream meadow as a real 3D place: Blender-made plants, grass and far billboards,
// all swaying in the wind. Near plants are full geometry; far ones are camera-facing
// cards rendered in Blender, swapped as you walk (LOD).
import * as THREE from 'three';

export const wind = {
  uTime: { value: 0 },
  uWind: { value: 1 },
  uGrow: { value: 1 },
  uCenter: { value: new THREE.Vector3() },
};

const WIND_GLSL = /* glsl */ `
uniform float uTime;
uniform float uWind;
uniform float uGrow;
uniform vec3 uCenter;
uniform float uHeight;
uniform float uAmp;
vec3 windOffset(vec3 ip, float h) {
  float ph = ip.x * 0.35 + ip.z * 0.27;
  float gust = 0.55 + 0.45 * sin(uTime * 0.45 - ip.x * 0.09 - ip.z * 0.05);
  float s = (sin(uTime * 1.6 + ph) * 0.6 + sin(uTime * 2.7 + ph * 1.7) * 0.25 + 0.35) * uWind * gust;
  float c = sin(uTime * 1.2 + ph * 0.8) * 0.35 * uWind;
  return vec3(s, 0.0, 0.45 * s + c) * h * h * uAmp;
}
float growOf(vec3 ip) {
  float d = length(ip.xz - uCenter.xz);
  return clamp(uGrow * 1.8 - d / 30.0, 0.0, 1.0);
}
`;

/** adds wind sway (and the grow-in effect) to an instanced standard material */
export function addWind(material, height, amp) {
  material.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, wind, { uHeight: { value: height }, uAmp: { value: amp } });
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\n' + WIND_GLSL)
      .replace('#include <begin_vertex>', `#include <begin_vertex>
#ifdef USE_INSTANCING
  vec3 ip = instanceMatrix[3].xyz;
  float sc2 = dot(instanceMatrix[0].xyz, instanceMatrix[0].xyz);
  float h = clamp(position.y / uHeight, 0.0, 1.5);
  vec3 wo = windOffset(ip + modelMatrix[3].xyz, h);
  // world-space wind → instance-local space (rotation + uniform scale)
  transformed += transpose(mat3(instanceMatrix)) * wo / sc2 * sqrt(sc2);
  float g = growOf(ip + modelMatrix[3].xyz);
  transformed.y *= g;
  transformed.xz *= mix(0.2, 1.0, g);
#endif
`);
  };
  material.customProgramCacheKey = () => 'wind' + height + '_' + amp;
}

function partsOf(root) {
  const out = [];
  root.updateMatrixWorld(true);
  root.traverse((o) => { if (o.isMesh) out.push({ geometry: o.geometry, material: o.material }); });
  return out;
}

class Instanced {
  constructor(parts, capacity, height, amp, group) {
    this.meshes = parts.map((p) => {
      const mat = p.material.clone();
      addWind(mat, height, amp);
      const m = new THREE.InstancedMesh(p.geometry, mat, capacity);
      m.count = 0;
      m.frustumCulled = false;
      group.add(m);
      return m;
    });
  }
  set(list) {
    const n = list.length;
    for (const m of this.meshes) {
      for (let i = 0; i < n; i++) m.setMatrixAt(i, list[i]);
      m.count = n;
      m.instanceMatrix.needsUpdate = true;
    }
  }
}

// ---------------------------------------------------------------- far cards
const DANDELION_BB = { w: 0.235 * 384 / 1024, h: 0.235 };
const SUNFLOWER_BB = { w: 0.36, h: 0.72 };

function billboardMaterial(tex, fog, bb, frontBack) {
  return new THREE.ShaderMaterial({
    uniforms: {
      ...wind,
      map: { value: tex },
      uFogColor: { value: fog.color },
      uFogNear: { value: fog.near },
      uFogFar: { value: fog.far },
      uTint: { value: new THREE.Color(1, 0.97, 0.92) },
      uHeight: { value: bb.h },
      uAmp: { value: frontBack ? 0.02 : 0.035 },
      uFrontBack: { value: frontBack ? 1 : 0 },
    },
    vertexShader: /* glsl */ `
${WIND_GLSL}
attribute float aCell;
varying vec2 vUv;
varying float vFog;
uniform float uFogNear;
uniform float uFogFar;
uniform float uFrontBack;
void main() {
  vec3 ip = (modelMatrix * vec4(instanceMatrix[3].xyz, 1.0)).xyz;
  // plants that face one way (sunflowers): show the back card when seen from behind
  vec3 face = mat3(modelMatrix) * instanceMatrix[2].xyz;
  float back = uFrontBack * step(dot(face.xz, cameraPosition.xz - ip.xz), 0.0);
  float sc = length(instanceMatrix[0].xyz);
  vec3 right = normalize(vec3(viewMatrix[0][0], 0.0, viewMatrix[2][0]));
  float h = position.y / uHeight;
  float g = growOf(ip);
  vec3 wp = ip + right * position.x * sc * mix(0.2, 1.0, g) + vec3(0.0, position.y * sc * g, 0.0) + windOffset(ip, h) * sc;
  vUv = vec2((uv.x + aCell + back) * 0.25, uv.y);
  vec4 mv = viewMatrix * vec4(wp, 1.0);
  vFog = smoothstep(uFogNear, uFogFar, -mv.z);
  gl_Position = projectionMatrix * mv;
}`,
    fragmentShader: /* glsl */ `
uniform sampler2D map;
uniform vec3 uFogColor;
uniform vec3 uTint;
varying vec2 vUv;
varying float vFog;
void main() {
  vec4 c = texture2D(map, vUv);
  // stochastic (dithered) transparency: wispy fluff stays see-through
  float n = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
  if (c.a < max(0.08, n * 0.92)) discard;
  gl_FragColor = vec4(mix(c.rgb * uTint, uFogColor, vFog), 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`,
    side: THREE.DoubleSide,
  });
}

// ---------------------------------------------------------------- meadow
export class Meadow {
  /**
   * species 'dandelion' (default) uses meadow.glb; 'sunflower' uses sf_meadow.glb for the flowers and
   * borrows the grass from meadow.glb (grassGltf). sunU = where the sun is in the sky panorama (0..1).
   */
  constructor({ gltf, billboards, ground, sky, species = 'dandelion', grassGltf = null, sunU = 0.15, sunElev = 0.35 }) {
    this.species = species;
    const SF = species === 'sunflower';
    this.group = new THREE.Group();
    this.group.visible = false;
    // direction to the sun (local to the meadow; rotated with it in show())
    const su = sunU * Math.PI * 2;
    this.sunLocal = new THREE.Vector3(Math.cos(su), Math.tan(sunElev), Math.sin(su)).normalize();
    this.sunDir = this.sunLocal.clone();
    const fogColor = new THREE.Color(SF ? 0xe4e2bd : 0xf1ead0);
    this.fog = new THREE.Fog(fogColor, 10, 40);

    // sky backdrop (Blender panorama of the far meadow and the evening sky)
    sky.colorSpace = THREE.SRGBColorSpace;
    const sgeo = new THREE.SphereGeometry(140, 96, 48);
    sgeo.scale(-1, 1, 1);
    this.sky = new THREE.Mesh(sgeo, new THREE.MeshBasicMaterial({ map: sky, transparent: true, opacity: 0, depthWrite: false, fog: false, toneMapped: false }));
    this.sky.renderOrder = -10;

    // ground disc that melts into the panorama at its rim
    ground.colorSpace = THREE.SRGBColorSpace;
    ground.wrapS = ground.wrapT = THREE.RepeatWrapping;
    ground.repeat.set(26, 26);
    ground.anisotropy = 8;
    const gmat = new THREE.MeshStandardMaterial({ map: ground, color: new THREE.Color(1.5, 1.6, 1.3), roughness: 1, transparent: true, depthWrite: true });
    gmat.onBeforeCompile = (sh) => {
      sh.uniforms.uFade = this.groundFade = { value: 0 };
      sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec2 vLocal;')
        .replace('#include <begin_vertex>', '#include <begin_vertex>\nvLocal = position.xy;');
      sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec2 vLocal;\nuniform float uFade;')
        .replace('#include <dithering_fragment>', '#include <dithering_fragment>\ngl_FragColor.a *= uFade * (1.0 - smoothstep(24.0, 34.0, length(vLocal)));');
    };
    this.ground = new THREE.Mesh(new THREE.CircleGeometry(34, 96), gmat);
    this.ground.rotation.x = -Math.PI / 2;
    this.ground.renderOrder = -5;
    this.group.add(this.ground);

    // Blender meshes
    const pick = (n) => gltf.scene.getObjectByName(n);
    const fixMat = (root) => root.traverse((o) => {
      if (!o.isMesh) return;
      const m = o.material;
      m.side = THREE.DoubleSide;
      if (m.name === 'Pappus') {
        m.transparent = true;
        m.depthWrite = false;
        m.alphaTest = 0.02;
        m.envMapIntensity = 0.5;
      } else if (m.map && !['Stem', 'Achene', 'Receptacle', 'SfStem', 'SfDisc'].includes(m.name)) {
        m.transparent = false;
        m.depthWrite = true;
        m.alphaTest = 0.5;
        m.alphaToCoverage = true;
      }
      if (m.name === 'SfPetal') { m.emissive = new THREE.Color(0x3a1c00); m.emissiveMap = m.map; }
    });
    const grassRoot = (grassGltf || gltf).scene.getObjectByName('GrassClump');
    fixMat(grassRoot);
    let s = 12345;
    const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647);
    const M = (x, z, yaw, sc) => new THREE.Matrix4().compose(
      new THREE.Vector3(x, 0, z), new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), yaw), new THREE.Vector3(sc, sc, sc));
    this.plants = [];
    if (SF) {
      fixMat(pick('SunflowerPlant'));
      this.sunflowers = new Instanced(partsOf(pick('SunflowerPlant')), 110, 0.62, 0.02, this.group);
      // a field in rows, every head turned to the sun
      const faceYaw = Math.atan2(this.sunLocal.x, this.sunLocal.z);
      const rowDir = faceYaw + Math.PI / 2;
      const cr = Math.cos(rowDir), sr = Math.sin(rowDir);
      for (let i = -38; i <= 38; i++) {
        for (let j = -60; j <= 60; j++) {
          if (rnd() < 0.12) continue;
          const u = i * 0.72 + (rnd() - 0.5) * 0.25, v = j * 0.46 + (rnd() - 0.5) * 0.2;
          const x = u * cr - v * sr, z = u * sr + v * cr;
          const d = Math.hypot(x, z);
          if (d < 1.1 || d > 27) continue;
          this.plants.push({ x, z, yaw: faceYaw + (rnd() - 0.5) * 0.5, scale: 2.2 + rnd() * 0.75, cell: rnd() < 0.5 ? 0 : 2 });
        }
      }
    } else {
      for (const n of ['ClockPlant', 'FlowerPlant', 'Rosette']) fixMat(pick(n));
      this.clocks = new Instanced(partsOf(pick('ClockPlant')), 48, 0.2, 0.035, this.group);
      this.flowers = new Instanced(partsOf(pick('FlowerPlant')), 60, 0.17, 0.035, this.group);
      this.rosettes = new Instanced(partsOf(pick('Rosette')), 400, 0.1, 0.008, this.group);
      for (let i = 0; i < 3200; i++) {
        const d = 1.0 + 28 * Math.pow(rnd(), 1.15);
        const a = rnd() * Math.PI * 2;
        this.plants.push({
          x: Math.cos(a) * d, z: Math.sin(a) * d, yaw: rnd() * 6.283,
          scale: 3.0 + rnd() * 1.7, clock: rnd() < 0.58, cell: 0,
        });
      }
      for (const p of this.plants) p.cell = p.clock ? (rnd() < 0.5 ? 0 : 1) : (rnd() < 0.5 ? 2 : 3);
    }
    this.grass = new Instanced(partsOf(grassRoot), 6500, 0.25, 0.06, this.group);
    for (const p of this.plants) p.m = M(p.x, p.z, p.yaw, p.scale);
    const grass = [];
    for (let i = 0; i < 6500; i++) {
      const d = 0.3 + 16 * Math.pow(rnd(), 0.9);
      const a = rnd() * Math.PI * 2;
      grass.push(M(Math.cos(a) * d, Math.sin(a) * d, rnd() * 6.283, 2.2 + rnd() * 1.6));
    }
    this.grass.set(grass);

    // far cards
    billboards.colorSpace = THREE.SRGBColorSpace;
    billboards.anisotropy = 4;
    const bb = SF ? SUNFLOWER_BB : DANDELION_BB;
    const bgeo = new THREE.PlaneGeometry(bb.w, bb.h).translate(0, bb.h / 2, 0);
    this.cellAttr = new THREE.InstancedBufferAttribute(new Float32Array(this.plants.length), 1);
    bgeo.setAttribute('aCell', this.cellAttr);
    this.cards = new THREE.InstancedMesh(bgeo, billboardMaterial(billboards, this.fog, bb, SF), this.plants.length);
    this.cards.frustumCulled = false;
    this.group.add(this.cards);
    this.lodT = 1e9;
    this.walk = new THREE.Vector3();
  }

  /** chooses full geometry for the nearest plants, cards for the rest */
  updateLOD(viewLocal) {
    const near = { c: [], f: [], r: [], s: [] };
    const sorted = this.plants.map((p) => [Math.hypot(p.x - viewLocal.x, p.z - viewLocal.z), p]).sort((a, b) => a[0] - b[0]);
    let k = 0;
    const SF = this.species === 'sunflower';
    for (const [d, p] of sorted) {
      if (SF && d < 9 && near.s.length < 110) { near.s.push(p.m); continue; }
      if (d < 12 && near.r.length < 400) near.r.push(p.m);
      if (d < 8 && p.clock && near.c.length < 48) { near.c.push(p.m); continue; }
      if (d < 8 && !p.clock && near.f.length < 60) { near.f.push(p.m); continue; }
      this.cards.setMatrixAt(k, p.m);
      this.cellAttr.array[k] = p.cell;
      k++;
    }
    this.cards.count = k;
    this.cards.instanceMatrix.needsUpdate = true;
    this.cellAttr.needsUpdate = true;
    if (SF) { this.sunflowers.set(near.s); return; }
    this.clocks.set(near.c);
    this.flowers.set(near.f);
    this.rosettes.set(near.r);
  }

  /** yaw turns the whole place (sky included) around the viewer */
  show(scene, at, yaw = 0) {
    this.group.position.copy(at);
    this.group.rotation.y = this.sky.rotation.y = yaw;
    this.sunDir.copy(this.sunLocal).applyAxisAngle(new THREE.Vector3(0, 1, 0), yaw);
    scene.add(this.group, this.sky);
    this.group.visible = this.sky.visible = true;
    wind.uCenter.value.copy(at);
    this.lodT = 1e9;
  }

  hide(scene) {
    scene.remove(this.group, this.sky);
    this.group.visible = this.sky.visible = false;
  }

  update(dt, t, viewPos, fade) {
    wind.uTime.value = t;
    wind.uWind.value = 0.8 + 0.4 * Math.sin(t * 0.21);
    wind.uGrow.value = fade;
    this.sky.material.opacity = Math.min(1, fade * 1.6);
    this.sky.position.copy(viewPos);
    if (this.groundFade) this.groundFade.value = Math.min(1, fade * 2);
    this.lodT += dt;
    if (this.lodT > 0.4) {
      this.lodT = 0;
      this.group.updateMatrixWorld();
      this.updateLOD(this.group.worldToLocal(new THREE.Vector3().copy(viewPos)));
    }
  }
}
