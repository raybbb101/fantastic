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
      numHands: 1,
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

  /** returns null or { points:[{x,y,z}], palm:{x,y}, size, handedness } in normalised video coords */
  detect(video, now) {
    if (!this.ready || video.readyState < 2) return this.result;
    if (video.currentTime === this.lastVideoTime) return this.result;
    this.lastVideoTime = video.currentTime;
    let r;
    try {
      r = this.lm.detectForVideo(video, now);
    } catch (e) {
      return this.result;
    }
    if (!r || !r.landmarks || !r.landmarks.length) {
      this.result = null;
      return null;
    }
    const pts = r.landmarks[0];
    let x = 0, y = 0;
    for (const i of PALM) { x += pts[i].x; y += pts[i].y; }
    x /= PALM.length; y /= PALM.length;
    // nudge from the knuckle line towards the middle of the palm
    x = x * 0.85 + pts[0].x * 0.15;
    y = y * 0.85 + pts[0].y * 0.15;
    const vw = video.videoWidth, vh = video.videoHeight;
    const d = (a, b) => Math.hypot((pts[a].x - pts[b].x) * vw, (pts[a].y - pts[b].y) * vh);
    // wrist→middle-knuckle and index→pinky knuckle spans (pixels), robust to rotation
    const size = Math.max(d(0, 9), d(5, 17) * 1.25);
    this.result = {
      points: pts,
      palm: { x, y },
      size,
      handedness: r.handedness && r.handedness[0] && r.handedness[0][0] ? r.handedness[0][0].categoryName : '',
    };
    return this.result;
  }
}
