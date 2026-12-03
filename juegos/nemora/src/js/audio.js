// Paisaje sonoro generativo original. No requiere samples externos.
export class AudioEngine {
  constructor(settings) {
    this.settings = settings;
    this.ctx = null;
    this.master = null;
    this.music = null;
    this.sfx = null;
    this.ambientNodes = [];
    this.nextChime = 0;
    this.mood = 'city';
  }

  async unlock() {
    if (!this.ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      this.ctx = new AC();
      this.master = this.ctx.createGain();
      this.music = this.ctx.createGain();
      this.sfx = this.ctx.createGain();
      this.music.gain.value = 0.32;
      this.sfx.gain.value = 0.62;
      this.music.connect(this.master);
      this.sfx.connect(this.master);
      this.master.connect(this.ctx.destination);
      this.applySettings();
      this.startAmbience(this.mood);
    }
    if (this.ctx.state === 'suspended') await this.ctx.resume();
  }

  applySettings() {
    if (!this.ctx || !this.master) return;
    const now = this.ctx.currentTime;
    this.master.gain.setTargetAtTime(this.settings.sound ? 0.72 : 0, now, 0.04);
  }

  setMood(mood) {
    this.mood = mood;
    if (this.ctx) this.startAmbience(mood);
  }

  stopAmbience() {
    for (const node of this.ambientNodes) {
      try { node.stop?.(); } catch {}
      try { node.disconnect?.(); } catch {}
    }
    this.ambientNodes = [];
  }

  startAmbience(mood) {
    if (!this.ctx) return;
    this.stopAmbience();
    const now = this.ctx.currentTime;
    const roots = { city: 55, cistern: 48, choir: 61.5, dawn: 65.4 };
    const root = roots[mood] || 55;
    const filter = this.ctx.createBiquadFilter();
    filter.type = 'lowpass';
    filter.frequency.value = mood === 'dawn' ? 540 : 330;
    filter.Q.value = 0.8;
    filter.connect(this.music);
    [1, 1.5, 2.01].forEach((ratio, i) => {
      const osc = this.ctx.createOscillator();
      const gain = this.ctx.createGain();
      osc.type = i === 1 ? 'sine' : 'triangle';
      osc.frequency.value = root * ratio;
      osc.detune.value = i * 4 - 3;
      gain.gain.value = [0.075, 0.026, 0.016][i];
      osc.connect(gain).connect(filter);
      osc.start(now);
      this.ambientNodes.push(osc, gain);
    });

    // Ruido filtrado: lluvia, agua o viento según el capítulo.
    const length = this.ctx.sampleRate * 3;
    const buffer = this.ctx.createBuffer(1, length, this.ctx.sampleRate);
    const data = buffer.getChannelData(0);
    let last = 0;
    for (let i = 0; i < length; i++) {
      const white = Math.random() * 2 - 1;
      last = last * 0.985 + white * 0.015;
      data[i] = last * 2.8;
    }
    const noise = this.ctx.createBufferSource();
    const noiseFilter = this.ctx.createBiquadFilter();
    const noiseGain = this.ctx.createGain();
    noise.buffer = buffer;
    noise.loop = true;
    noiseFilter.type = mood === 'cistern' ? 'lowpass' : 'bandpass';
    noiseFilter.frequency.value = mood === 'city' ? 1250 : mood === 'dawn' ? 680 : 480;
    noiseFilter.Q.value = 0.45;
    noiseGain.gain.value = mood === 'city' ? 0.12 : 0.075;
    noise.connect(noiseFilter).connect(noiseGain).connect(this.music);
    noise.start(now);
    this.ambientNodes.push(noise, noiseFilter, noiseGain, filter);
    this.nextChime = now + 2;
  }

  update() {
    if (!this.ctx || this.ctx.state !== 'running') return;
    const now = this.ctx.currentTime;
    if (now >= this.nextChime) {
      const roots = { city: 220, cistern: 196, choir: 246.94, dawn: 261.63 };
      const scale = [1, 1.1892, 1.3348, 1.4983, 1.7818];
      const note = roots[this.mood] * scale[Math.floor(Math.random() * scale.length)];
      this.tone(note, 2.8, 0.034, 'sine', this.music, 0.02);
      if (Math.random() > 0.55) this.tone(note / 2, 4.2, 0.018, 'sine', this.music, 0.4);
      this.nextChime = now + 3.5 + Math.random() * 5;
    }
  }

  tone(freq, duration = 0.2, volume = 0.12, type = 'sine', destination = null, delay = 0, endFreq = null) {
    if (!this.ctx || !this.settings.sound) return;
    const now = this.ctx.currentTime + delay;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(Math.max(20, freq), now);
    if (endFreq) osc.frequency.exponentialRampToValueAtTime(Math.max(20, endFreq), now + duration);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.exponentialRampToValueAtTime(Math.max(0.0002, volume), now + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);
    osc.connect(gain).connect(destination || this.sfx);
    osc.start(now);
    osc.stop(now + duration + 0.05);
  }

  noise(duration = 0.15, volume = 0.08, frequency = 700) {
    if (!this.ctx || !this.settings.sound) return;
    const length = Math.ceil(this.ctx.sampleRate * duration);
    const buffer = this.ctx.createBuffer(1, length, this.ctx.sampleRate);
    const data = buffer.getChannelData(0);
    for (let i = 0; i < length; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / length);
    const src = this.ctx.createBufferSource();
    const filter = this.ctx.createBiquadFilter();
    const gain = this.ctx.createGain();
    filter.type = 'lowpass';
    filter.frequency.value = frequency;
    gain.gain.value = volume;
    src.buffer = buffer;
    src.connect(filter).connect(gain).connect(this.sfx);
    src.start();
  }

  play(name, surface = 'concrete') {
    if (!this.ctx || !this.settings.sound) return;
    switch (name) {
      case 'jump': this.noise(0.18, 0.09, 520); this.tone(130, 0.2, 0.07, 'sine', null, 0, 210); break;
      case 'land': this.noise(0.16, surface === 'metal' ? 0.12 : 0.08, surface === 'metal' ? 1050 : 420); break;
      case 'step': this.noise(0.065, surface === 'metal' ? 0.06 : 0.035, surface === 'metal' ? 900 : 360); break;
      case 'pulse':
        this.tone(155, 0.8, 0.16, 'sine', null, 0, 62);
        this.tone(690, 0.65, 0.085, 'sine', null, 0, 180);
        this.tone(1040, 0.42, 0.03, 'triangle', null, 0.04, 410);
        break;
      case 'switch': this.tone(220, 0.5, 0.09, 'sine'); this.tone(330, 0.55, 0.08, 'sine', null, 0.1); this.tone(495, 0.7, 0.07, 'sine', null, 0.2); break;
      case 'checkpoint': this.tone(293.66, 1.2, 0.07, 'sine'); this.tone(440, 1.5, 0.05, 'sine', null, 0.14); break;
      case 'memory': this.tone(523.25, 1.5, 0.06, 'sine'); this.tone(659.25, 1.6, 0.045, 'sine', null, 0.12); this.tone(783.99, 1.8, 0.035, 'sine', null, 0.25); break;
      case 'alert': this.tone(180, 0.3, 0.13, 'sawtooth', null, 0, 120); this.tone(180, 0.3, 0.1, 'sawtooth', null, 0.34, 120); break;
      case 'death': this.tone(170, 1.1, 0.13, 'triangle', null, 0, 42); this.noise(0.6, 0.08, 300); break;
      case 'ui': this.tone(420, 0.08, 0.045, 'sine', null, 0, 520); break;
      case 'complete': [261.63, 329.63, 392, 523.25].forEach((n, i) => this.tone(n, 1.8, 0.055, 'sine', null, i * 0.15)); break;
    }
  }
}
