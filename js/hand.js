// Palm tracking with MediaPipe Hand Landmarker (runs fully in the browser).
import { FilesetResolver, HandLandmarker } from '../vendor/mediapipe/vision_bundle.mjs';

const PALM = [0, 5, 9, 13, 17];

export class HandTracker {
  constructor() {
    this.ready = false;
    this.lastVideoTime = -1;
    this.result = null;
  }

  async init(onProgress) {
    const fileset = await FilesetResolver.forVisionTasks(new URL('../vendor/mediapipe/wasm', import.meta.url).href);
    const opts = (delegate) => ({
      baseOptions: { modelAssetPath: new URL('../models/hand_landmarker.task', import.meta.url).href, delegate },
      runningMode: 'VIDEO',
      numHands: 2,
      minHandDetectionConfidence: 0.5,
      minHandPresenceConfidence: 0.5,
      minTrackingConfidence: 0.5,
    });
    try {
      this.lm = await HandLandmarker.createFromOptions(fileset, opts('GPU'));
    } catch (e) {
      console.warn('GPU delegate failed, using CPU', e);
      this.lm = await HandLandmarker.createFromOptions(fileset, opts('CPU'));
    }
    this.ready = true;
    onProgress && onProgress();
  }

  /** returns [] or a list of hands: { points, palm:{x,y}, size, handedness, ring } (normalised video coords) */
  detect(video, now) {
    if (!this.ready || video.readyState < 2) return this.result || [];
    if (video.currentTime === this.lastVideoTime) return this.result || [];
    this.lastVideoTime = video.currentTime;
    let r;
    try {
      r = this.lm.detectForVideo(video, now);
    } catch (e) {
      return this.result || [];
    }
    const vw = video.videoWidth, vh = video.videoHeight;
    this.result = (r && r.landmarks ? r.landmarks : []).map((pts, k) => {
      let x = 0, y = 0;
      for (const i of PALM) { x += pts[i].x; y += pts[i].y; }
      x /= PALM.length; y /= PALM.length;
      x = x * 0.85 + pts[0].x * 0.15;
      y = y * 0.85 + pts[0].y * 0.15;
      const d = (a, b) => Math.hypot((pts[a].x - pts[b].x) * vw, (pts[a].y - pts[b].y) * vh);
      const size = Math.max(d(0, 9), d(5, 17) * 1.25);
      // finger ring (OK sign / pinch circle): thumb tip touches index tip and the index is curled into a loop
      const pinch = d(4, 8) / size;
      const loop = d(6, 3) / size; // opening of the loop between index middle joint and thumb
      const curled = d(8, 5) / size < 0.75;
      const ring = pinch < 0.33 && loop > 0.12 && curled;
      const cx = (pts[4].x + pts[8].x + pts[6].x + pts[3].x + pts[5].x) / 5;
      const cy = (pts[4].y + pts[8].y + pts[6].y + pts[3].y + pts[5].y) / 5;
      const extended = [8, 12, 16, 20].filter((t) => d(t, 0) > d(t - 2, 0) * 1.05).length; // open palm
      return {
        points: pts, palm: { x, y }, size, ring, ringCenter: { x: cx, y: cy }, ringSize: d(6, 3),
        open: extended >= 3,
        handedness: r.handedness && r.handedness[k] && r.handedness[k][0] ? r.handedness[k][0].categoryName : '',
      };
    });
    return this.result;
  }
}
