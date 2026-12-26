const VISION_CDN = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.22/wasm";
const VISION_ESM = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.22/+esm";
const MODEL_URL =
  "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task";

export class WebHandTracker {
  constructor() {
    this.landmarker = null;
    this.video = null;
    this.stream = null;
    this.lastVideoTime = -1;
    this.lastResult = { tip: null, landmarks: null };
  }

  async start(videoEl, onStatus) {
    this.video = videoEl;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error("This browser does not support webcam access (getUserMedia).");
    }

    onStatus?.("Requesting camera permission...");
    this.stream = await navigator.mediaDevices.getUserMedia({
      video: {
        facingMode: "user",
        width: { ideal: 1280 },
        height: { ideal: 720 },
      },
      audio: false,
    });
    this.video.srcObject = this.stream;
    await this.video.play();

    onStatus?.("Loading MediaPipe Hand Landmarker...");
    const vision = await import(VISION_ESM);
    const { FilesetResolver, HandLandmarker } = vision;
    const fileset = await FilesetResolver.forVisionTasks(VISION_CDN);

    try {
      this.landmarker = await HandLandmarker.createFromOptions(fileset, {
        baseOptions: { modelAssetPath: MODEL_URL, delegate: "GPU" },
        runningMode: "VIDEO",
        numHands: 1,
        minHandDetectionConfidence: 0.45,
        minHandPresenceConfidence: 0.45,
        minTrackingConfidence: 0.4,
      });
    } catch {
      this.landmarker = await HandLandmarker.createFromOptions(fileset, {
        baseOptions: { modelAssetPath: MODEL_URL, delegate: "CPU" },
        runningMode: "VIDEO",
        numHands: 1,
        minHandDetectionConfidence: 0.45,
        minHandPresenceConfidence: 0.45,
        minTrackingConfidence: 0.4,
      });
    }
    this.lastVideoTime = -1;
  }

  detect() {
    if (!this.landmarker || !this.video || this.video.readyState < 2) {
      return { tip: null, landmarks: null };
    }
    const videoTime = this.video.currentTime;
    if (videoTime === this.lastVideoTime) {
      return this.lastResult;
    }
    this.lastVideoTime = videoTime;

    const result = this.landmarker.detectForVideo(this.video, performance.now());
    if (!result.landmarks || result.landmarks.length === 0) {
      this.lastResult = { tip: null, landmarks: null };
      return this.lastResult;
    }

    // Mirror X coordinate so moving right moves the snake right
    const lms = result.landmarks[0].map((lm) => ({ x: 1 - lm.x, y: lm.y }));
    this.lastResult = { tip: lms[8], landmarks: lms };
    return this.lastResult;
  }

  stop() {
    if (this.stream) {
      for (const track of this.stream.getTracks()) track.stop();
      this.stream = null;
    }
    if (this.video) {
      this.video.srcObject = null;
    }
    if (this.landmarker) {
      try {
        this.landmarker.close();
      } catch {
        // ignore close errors
      }
      this.landmarker = null;
    }
    this.lastResult = { tip: null, landmarks: null };
  }
}
