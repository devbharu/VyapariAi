// Each uploaded segment stays under 26s (inside Sarvam REST STT's 30s cap) while allowing up to 5 minutes total speech.
export const MAX_RECORD_MS = 300000;
const SEGMENT_MS = 25000;
const MIME_CANDIDATES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus'];

export class MicrophoneError extends Error {}

export class VoiceRecorder {
  #stream = null;
  #recorder = null;
  #chunks = [];
  #segments = [];
  #context = null;
  #frame = 0;
  #timer = 0;
  #segmentTimer = 0;
  #tickTimer = 0;
  #startedAt = 0;
  #level = 0;

  constructor({ onLevel = () => {}, onAutoStop = () => {}, onTick = () => {} } = {}) {
    this.onLevel = onLevel;
    this.onAutoStop = onAutoStop;
    this.onTick = onTick;
  }

  static supported() {
    return Boolean(navigator.mediaDevices?.getUserMedia) && typeof MediaRecorder !== 'undefined';
  }

  static #mime() {
    return MIME_CANDIDATES.find((m) => MediaRecorder.isTypeSupported(m)) || '';
  }

  async start() {
    if (!VoiceRecorder.supported()) throw new MicrophoneError('This browser cannot record audio.');
    try {
      this.#stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
    } catch {
      throw new MicrophoneError('Microphone access is blocked. Allow it in the browser settings, then tap again.');
    }
    this.#segments = [];
    this.#startedAt = Date.now();
    this.#startSegment();
    this.#watchLevel();
    this.onTick(0, MAX_RECORD_MS);
    this.#tickTimer = window.setInterval(() => {
      this.onTick(Math.min(MAX_RECORD_MS, Date.now() - this.#startedAt), MAX_RECORD_MS);
    }, 500);
    this.#segmentTimer = window.setInterval(() => this.#rotateSegment(), SEGMENT_MS);
    this.#timer = window.setTimeout(() => this.onAutoStop(), MAX_RECORD_MS);
  }

  #startSegment() {
    if (!this.#stream) return;
    const mimeType = VoiceRecorder.#mime();
    const rec = new MediaRecorder(this.#stream, mimeType ? { mimeType } : undefined);
    this.#recorder = rec;
    this.#chunks = [];
    rec.ondataavailable = (e) => e.data.size && this.#chunks.push(e.data);
    rec.start(250);
  }

  #rotateSegment() {
    const rec = this.#recorder;
    if (!rec || rec.state === 'inactive' || !this.#stream) return;
    const chunks = this.#chunks;
    const mime = rec.mimeType || 'audio/webm';
    rec.onstop = () => {
      if (chunks.length) this.#segments.push(new Blob(chunks, { type: mime }));
    };
    rec.stop();
    this.#startSegment();
  }

  #watchLevel() {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    this.#context = new Ctx();
    const analyser = this.#context.createAnalyser();
    analyser.fftSize = 512;
    this.#context.createMediaStreamSource(this.#stream).connect(analyser);
    const samples = new Uint8Array(analyser.fftSize);
    const tick = () => {
      analyser.getByteTimeDomainData(samples);
      let sum = 0;
      for (const s of samples) sum += ((s - 128) / 128) ** 2;
      const rms = Math.min(1, Math.sqrt(sum / samples.length) * 4);
      this.#level += (rms - this.#level) * 0.35;
      this.onLevel(this.#level);
      this.#frame = requestAnimationFrame(tick);
    };
    tick();
  }

  async stop() {
    const segments = await this.stopAll();
    return segments[segments.length - 1];
  }

  stopAll() {
    return new Promise((resolve, reject) => {
      const recorder = this.#recorder;
      if (!recorder || recorder.state === 'inactive') return reject(new MicrophoneError('Not recording.'));
      const chunks = this.#chunks;
      recorder.onstop = () => {
        if (chunks.length) {
          this.#segments.push(new Blob(chunks, { type: recorder.mimeType || 'audio/webm' }));
        }
        const result = this.#segments.slice();
        this.#release();
        resolve(result);
      };
      recorder.stop();
    });
  }

  cancel() {
    if (this.#recorder && this.#recorder.state !== 'inactive') this.#recorder.stop();
    this.#release();
  }

  #release() {
    clearTimeout(this.#timer);
    clearInterval(this.#segmentTimer);
    clearInterval(this.#tickTimer);
    cancelAnimationFrame(this.#frame);
    this.#stream?.getTracks().forEach((t) => t.stop());
    this.#context?.close().catch(() => {});
    this.#stream = this.#recorder = this.#context = null;
    this.#chunks = [];
    this.#segments = [];
    this.#level = 0;
    this.onLevel(0);
    this.onTick(0, MAX_RECORD_MS);
  }

  static extension(mime = '') {
    if (mime.includes('mp4')) return 'mp4';
    if (mime.includes('ogg')) return 'ogg';
    return 'webm';
  }
}
