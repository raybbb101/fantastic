// Device-orientation driven camera (3-DoF) so that things placed in the room stay put
// when the phone turns. Falls back to drag-to-look when no sensor is present.
import * as THREE from 'three';

const zee = new THREE.Vector3(0, 0, 1);
const euler = new THREE.Euler();
const q0 = new THREE.Quaternion();
const q1 = new THREE.Quaternion(-Math.sqrt(0.5), 0, 0, Math.sqrt(0.5)); // -90° around X

export class OrientationCamera {
  constructor(camera, dom) {
    this.camera = camera;
    this.has = false;
    this.data = null;
    this.yaw = 0;
    this.pitch = 0;
    this.offsetYaw = 0;
    this._onDO = (e) => {
      if (e.alpha == null && e.beta == null) return;
      this.data = e;
      this.has = true;
    };
    // drag-to-look fallback
    let drag = null;
    dom.addEventListener('pointerdown', (e) => { drag = { x: e.clientX, y: e.clientY }; });
    window.addEventListener('pointerup', () => { drag = null; });
    window.addEventListener('pointermove', (e) => {
      if (!drag || this.has) return;
      this.yaw += (e.clientX - drag.x) * 0.005;
      if (!this.dreamWalk) this.pitch = THREE.MathUtils.clamp(this.pitch + (e.clientY - drag.y) * 0.005, -1.4, 1.4);
      drag = { x: e.clientX, y: e.clientY };
    });
  }

  async enable() {
    try {
      if (typeof DeviceOrientationEvent !== 'undefined' && DeviceOrientationEvent.requestPermission) {
        const r = await DeviceOrientationEvent.requestPermission();
        if (r !== 'granted') return false;
      }
    } catch (_) { /* ignore */ }
    window.addEventListener('deviceorientation', this._onDO);
    return true;
  }

  screenAngle() {
    const o = (screen.orientation && screen.orientation.angle) || window.orientation || 0;
    return THREE.MathUtils.degToRad(o);
  }

  update() {
    const cam = this.camera;
    if (this.has && this.data) {
      const a = THREE.MathUtils.degToRad(this.data.alpha || 0) + this.offsetYaw;
      const b = THREE.MathUtils.degToRad(this.data.beta || 0);
      const g = THREE.MathUtils.degToRad(this.data.gamma || 0);
      euler.set(b, a, -g, 'YXZ');
      cam.quaternion.setFromEuler(euler);
      cam.quaternion.multiply(q1);
      cam.quaternion.multiply(q0.setFromAxisAngle(zee, -this.screenAngle()));
    } else {
      euler.set(-this.pitch, -this.yaw, 0, 'YXZ');
      cam.quaternion.setFromEuler(euler);
    }
  }
}
