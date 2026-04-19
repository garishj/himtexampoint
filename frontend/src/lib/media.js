// Media helpers for HIMT: webcam/mic/screen streams + VAD + recorder.

export async function getCamMicStream() {
  return navigator.mediaDevices.getUserMedia({
    video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: "user" },
    audio: { echoCancellation: true, noiseSuppression: true, sampleRate: 44100 },
  });
}

export async function getScreenStream() {
  return navigator.mediaDevices.getDisplayMedia({
    video: { frameRate: { ideal: 10 } },
    audio: false,
  });
}

export function supportedMime() {
  const candidates = [
    "video/webm;codecs=vp9,opus",
    "video/webm;codecs=vp8,opus",
    "video/webm",
    "audio/webm;codecs=opus",
    "audio/webm",
  ];
  for (const m of candidates) {
    if (typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(m)) return m;
  }
  return "";
}

export function pickMime(prefVideo = true) {
  const list = prefVideo
    ? ["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm"]
    : ["audio/webm;codecs=opus", "audio/webm"];
  for (const m of list) {
    if (typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(m)) return m;
  }
  return "";
}

export class ChunkedRecorder {
  constructor(stream, mime) {
    this.stream = stream;
    this.mime = mime || "";
    this.chunks = [];
    this.recorder = null;
  }
  start() {
    const opts = this.mime ? { mimeType: this.mime } : undefined;
    this.recorder = new MediaRecorder(this.stream, opts);
    this.recorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) this.chunks.push(e.data);
    };
    this.recorder.start(1000);
  }
  async stop() {
    return new Promise((resolve) => {
      if (!this.recorder) return resolve(null);
      this.recorder.onstop = () => {
        const blob = new Blob(this.chunks, { type: this.mime || "video/webm" });
        resolve(blob);
      };
      if (this.recorder.state !== "inactive") this.recorder.stop();
      else resolve(new Blob(this.chunks, { type: this.mime || "video/webm" }));
    });
  }
}

// Voice Activity Detector using Web Audio API.
export class VAD {
  constructor(audioStream, { threshold = 0.022, onActive } = {}) {
    this.stream = audioStream;
    this.threshold = threshold;
    this.onActive = onActive;
    this.ctx = null;
    this.src = null;
    this.analyser = null;
    this.raf = null;
    this.level = 0;
    this.active = false;
  }
  start() {
    this.ctx = new (window.AudioContext || window.webkitAudioContext)();
    this.src = this.ctx.createMediaStreamSource(this.stream);
    this.analyser = this.ctx.createAnalyser();
    this.analyser.fftSize = 1024;
    this.src.connect(this.analyser);
    const data = new Uint8Array(this.analyser.fftSize);
    const loop = () => {
      this.analyser.getByteTimeDomainData(data);
      let sumSq = 0;
      for (let i = 0; i < data.length; i++) {
        const v = (data[i] - 128) / 128;
        sumSq += v * v;
      }
      const rms = Math.sqrt(sumSq / data.length);
      this.level = rms;
      const wasActive = this.active;
      this.active = rms > this.threshold;
      if (this.active && !wasActive && this.onActive) this.onActive();
      this.raf = requestAnimationFrame(loop);
    };
    loop();
  }
  stop() {
    if (this.raf) cancelAnimationFrame(this.raf);
    try { this.src && this.src.disconnect(); } catch (e) {}
    try { this.ctx && this.ctx.close(); } catch (e) {}
  }
}

export async function blobToFormFile(blob, name) {
  return new File([blob], name, { type: blob.type });
}

export function stopAllTracks(stream) {
  if (!stream) return;
  try { stream.getTracks().forEach((t) => t.stop()); } catch (e) {}
}
