export class SoundPlayer {
  constructor(enabled = true) {
    this.enabled = enabled;
    this.ctx = null;
  }

  unlock() {
    if (!this.enabled) return;
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx) {
        this.ctx = new AudioCtx();
      }
    }
    if (this.ctx && this.ctx.state === "suspended") {
      this.ctx.resume().catch(() => {});
    }
  }

  toggle() {
    this.enabled = !this.enabled;
    if (this.enabled) this.unlock();
    return this.enabled;
  }

  playSequence(tones) {
    if (!this.enabled) return;
    this.unlock();
    if (!this.ctx) return;

    let offset = this.ctx.currentTime;
    for (const [freq, durationMs, type = "triangle", gainPeak = 0.09] of tones) {
      const dur = durationMs / 1000;
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, offset);

      gain.gain.setValueAtTime(0.0001, offset);
      gain.gain.linearRampToValueAtTime(gainPeak, offset + 0.01);
      gain.gain.exponentialRampToValueAtTime(0.0001, offset + dur);

      osc.connect(gain);
      gain.connect(this.ctx.destination);
      osc.start(offset);
      osc.stop(offset + dur + 0.02);
      offset += dur;
    }
  }

  playEat() {
    this.playSequence([
      [660, 45, "triangle", 0.09],
      [990, 65, "sine", 0.08],
    ]);
  }

  playSpecial() {
    this.playSequence([
      [784, 48, "sine", 0.1],
      [1046, 48, "sine", 0.1],
      [1318, 85, "triangle", 0.1],
    ]);
  }

  playMission() {
    this.playSequence([
      [523, 55, "triangle", 0.1],
      [659, 55, "triangle", 0.1],
      [784, 60, "sine", 0.1],
      [1046, 120, "sine", 0.11],
    ]);
  }

  playVictory() {
    this.playSequence([
      [523, 65, "triangle", 0.11],
      [659, 65, "triangle", 0.11],
      [784, 65, "triangle", 0.11],
      [1046, 95, "sine", 0.12],
      [1318, 190, "sine", 0.12],
    ]);
  }

  playShieldBreak() {
    this.playSequence([
      [440, 75, "sawtooth", 0.07],
      [294, 110, "triangle", 0.08],
    ]);
  }

  playGameOver() {
    this.playSequence([
      [330, 120, "sawtooth", 0.07],
      [247, 140, "sawtooth", 0.06],
      [185, 220, "triangle", 0.07],
    ]);
  }
}
