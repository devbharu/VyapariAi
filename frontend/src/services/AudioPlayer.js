// A tiny silent WAV, played inside a tap so mobile browsers later allow the spoken reply to start.
const SILENCE = 'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA=';

export class AudioPlayer {
  #audio = null;
  #done = null;

  unlock() {
    this.stop();
    this.#audio = new Audio(SILENCE);
    this.#audio.play().catch(() => {});
  }

  play(base64, mime = 'audio/wav') {
    return new Promise((resolve) => {
      const audio = this.#audio ?? new Audio();
      this.#audio = audio;
      this.#done = resolve;
      audio.onended = audio.onerror = () => this.#finish();
      audio.src = `data:${mime};base64,${base64}`;
      audio.play().catch(() => this.#finish());
    });
  }

  stop() {
    if (this.#audio) {
      this.#audio.onended = this.#audio.onerror = null;
      this.#audio.pause();
    }
    this.#finish();
  }

  #finish() {
    const done = this.#done;
    this.#done = null;
    done?.();
  }
}
