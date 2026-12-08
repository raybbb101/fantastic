// Detects someone blowing into the phone microphone.
// Blowing produces loud, broadband, low-frequency-heavy noise (wind on the mic),
// unlike speech which is tonal and mostly mid-frequency.

export class BreathDetector {
  constructor() {
    this.active = false;
    this.strength = 0; // 0..1, smoothed
    this.level = 0; // raw meter for the UI
  }

  async start() {
    if (this.active) return;
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
    });
    const AC = window.AudioContext || window.webkitAudioContext;
    this.ctx = new AC();
    const src = this.ctx.createMediaStreamSource(this.stream);
    this.an = this.ctx.createAnalyser();
    this.an.fftSize = 1024;
    this.an.smoothingTimeConstant = 0.2;
    src.connect(this.an);
    this.time = new Float32Array(this.an.fftSize);
    this.freq = new Float32Array(this.an.frequencyBinCount);
    this.noise = null;
    this.t0 = performance.now();
    this.hold = 0;
    this.active = true;
  }

  stop() {
    this.active = false;
    this.strength = 0;
    this.level = 0;
    if (this.stream) this.stream.getTracks().forEach((t) => t.stop());
    if (this.ctx) this.ctx.close().catch(() => {});
    this.stream = this.ctx = null;
  }

  // call every frame; returns blow strength 0..1
  update(dt) {
    if (!this.active) return 0;
    this.an.getFloatTimeDomainData(this.time);
    let sum = 0;
    for (let i = 0; i < this.time.length; i++) sum += this.time[i] * this.time[i];
    const rms = Math.sqrt(sum / this.time.length);
    this.an.getFloatFrequencyData(this.freq);
    const binHz = this.ctx.sampleRate / this.an.fftSize;
    let low = 0, mid = 0, nLow = 0, nMid = 0, flatNum = 0, flatDen = 0;
    for (let i = 1; i < this.freq.length; i++) {
      const hz = i * binHz;
      const p = Math.pow(10, this.freq[i] / 10);
      if (hz < 600) { low += p; nLow++; } else if (hz < 4000) { mid += p; nMid++; }
      if (hz < 4000) { flatNum += Math.log(p + 1e-12); flatDen += p; }
    }
    const n = nLow + nMid;
    const flatness = Math.exp(flatNum / n) / (flatDen / n + 1e-12); // spectral flatness 0..1
    const lowRatio = (low / nLow) / (mid / nMid + 1e-12);
    // ambient calibration during the first 350 ms
    const since = performance.now() - this.t0;
    if (since < 350) {
      this.noise = this.noise == null ? rms : Math.max(this.noise, rms);
      return 0;
    }
    const thr = Math.max(0.035, (this.noise || 0.01) * 3.2);
    const loud = rms > thr;
    const blowish = lowRatio > 2.2 || flatness > 0.25;
    this.level = Math.min(1, rms / 0.35);
    let target = 0;
    if (loud && blowish) {
      this.hold = Math.min(this.hold + dt, 0.5);
      if (this.hold > 0.08) target = Math.min(1, (rms - thr) / 0.25 + 0.25);
    } else {
      this.hold = Math.max(0, this.hold - dt * 2);
    }
    const k = target > this.strength ? 0.35 : 0.12;
    this.strength += (target - this.strength) * k;
    if (this.strength < 0.02) this.strength = 0;
    return this.strength;
  }
}
