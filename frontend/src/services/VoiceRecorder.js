const MAX_MS = 28000; // Sarvam REST speech-to-text accepts up to 30 seconds
const MIME_CANDIDATES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus'];

export class MicrophoneError extends Error {}

export class VoiceRecorder {
  #stream = null;
  #recorder = null;
  #chunks = [];
  #context = null;
  #frame = 0;
  #timer = 0;
  #level = 0;

  constructor({ onLevel = () => {}, onAutoStop = () => {} } = {}) {
    this.onLevel = onLevel;
    this.onAutoStop = onAutoStop;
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
    const mimeType = VoiceRecorder.#mime();
    this.#recorder = new MediaRecorder(this.#stream, mimeType ? { mimeType } : undefined);
    this.#chunks = [];
    this.#recorder.ondataavailable = (e) => e.data.size && this.#chunks.push(e.data);
    this.#recorder.start(250);
    this.#watchLevel();
    this.#timer = window.setTimeout(() => this.onAutoStop(), MAX_MS);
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

  stop() {
    return new Promise((resolve, reject) => {
      const recorder = this.#recorder;
      if (!recorder || recorder.state === 'inactive') return reject(new MicrophoneError('Not recording.'));
      recorder.onstop = () => {
        const blob = new Blob(this.#chunks, { type: recorder.mimeType || 'audio/webm' });
        this.#release();
        resolve(blob);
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
    cancelAnimationFrame(this.#frame);
    this.#stream?.getTracks().forEach((t) => t.stop());
    this.#context?.close().catch(() => {});
    this.#stream = this.#recorder = this.#context = null;
    this.#level = 0;
    this.onLevel(0);
  }

  static extension(mime = '') {
    if (mime.includes('mp4')) return 'mp4';
    if (mime.includes('ogg')) return 'ogg';
    return 'webm';
  }
}
