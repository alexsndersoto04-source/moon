import { GAME, LEVELS, ENDINGS } from './data.js';
import { AudioEngine } from './audio.js';

export const SAVE_KEY = 'nemora-save-v1';
export const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const lerp = (a, b, t) => a + (b - a) * t;
export const approach = (v, target, amount) => v < target ? Math.min(v + amount, target) : Math.max(v - amount, target);
export const overlap = (a, b) => a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
export const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

export function defaultSave() {
  return {
    version: 1,
    unlocked: 1,
    lastLevel: 0,
    completed: [],
    memories: [],
    checkpoints: {},
    endings: [],
    deaths: 0,
    playTime: 0,
    settings: { sound: true, haptics: true, reducedShake: false, leftHanded: false, touchOpacity: 0.82 },
  };
}

export function loadSave() {
  try {
    const raw = JSON.parse(localStorage.getItem(SAVE_KEY));
    if (!raw || typeof raw !== 'object') return defaultSave();
    const base = defaultSave();
    return { ...base, ...raw, settings: { ...base.settings, ...(raw.settings || {}) } };
  } catch {
    return defaultSave();
  }
}

function lineIntersectsRect(x1, y1, x2, y2, r) {
  // Muestreo segmentado: suficiente para visión de celadores a 60 Hz.
  const steps = Math.ceil(Math.hypot(x2 - x1, y2 - y1) / 24);
  for (let i = 1; i < steps; i++) {
    const t = i / steps;
    const x = lerp(x1, x2, t);
    const y = lerp(y1, y2, t);
    if (x > r.x && x < r.x + r.w && y > r.y && y < r.y + r.h) return true;
  }
  return false;
}

export class Game {
  constructor(canvas, ui, assets) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d', { alpha: false });
    this.ui = ui;
    this.assets = assets;
    this.save = loadSave();
    this.audio = new AudioEngine(this.save.settings);
    this.state = 'title';
    this.input = { left: false, right: false, down: false, jump: false, interact: false, pulse: false };
    this.view = { w: 1280, h: 720, scale: 1, dpr: 1 };
    this.time = 0;
    this.level = null;
    this.player = null;
    this.camera = { x: 0, y: 0, shake: 0 };
    this.pulses = [];
    this.particles = [];
    this.toasts = [];
    this.fade = 0;
    this.hudClock = 0;
    this.accumulator = 0;
    this.lastFrame = performance.now();
    this.resize();
  }

  resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = window.innerWidth;
    const h = window.innerHeight;
    this.canvas.width = Math.round(w * dpr);
    this.canvas.height = Math.round(h * dpr);
    this.canvas.style.width = `${w}px`;
    this.canvas.style.height = `${h}px`;
    this.view.dpr = dpr;
    this.view.scale = h / 720;
    this.view.w = clamp(w / this.view.scale, 760, 1800);
    // En pantallas muy anchas se limita el campo de visión sin deformar.
    if (w / this.view.scale > 1800) this.view.scale = w / 1800;
    this.view.h = h / this.view.scale;
    if (this.view.h > 820) {
      this.view.scale = h / 820;
      this.view.h = 820;
      this.view.w = w / this.view.scale;
    }
  }

  persist() {
    try { localStorage.setItem(SAVE_KEY, JSON.stringify(this.save)); } catch {}
  }

  setInput(name, value) {
    if (!(name in this.input)) return;
    if (value && !this.input[name]) this.input[`${name}Pressed`] = true;
    this.input[name] = value;
  }

  clearPressed() {
    for (const key of ['jump', 'interact', 'pulse']) this.input[`${key}Pressed`] = false;
  }

  resetInputs() {
    this.clearPressed();
    for (const key of Object.keys(this.input)) this.input[key] = false;
  }

  async startLevel(index, useCheckpoint = true) {
    await this.audio.unlock();
    this.audio.play('ui');
    index = clamp(index, 0, this.save.unlocked - 1);
    this.levelIndex = index;
    this.level = JSON.parse(JSON.stringify(LEVELS[index]));
    this.level.time = 0;
    this.level.switches.forEach(s => Object.assign(s, { active: false, timer: 0, flash: 0, cooldown: 0 }));
    this.level.bridges?.forEach(b => { b.open = 0; });
    this.level.watchers?.forEach(w => Object.assign(w, {
      baseY: w.y, alert: 0, stun: 0, vx: 0, phase: Math.random() * Math.PI * 2, lastSeen: false,
    }));
    const cpIndex = useCheckpoint ? (this.save.checkpoints[this.level.id] || 0) : 0;
    const cp = this.level.checkpoints[clamp(cpIndex, 0, this.level.checkpoints.length - 1)];
    this.spawn = { x: cp?.x ?? this.level.spawn.x, y: (cp?.y ?? 620) - 112 };
    this.player = this.makePlayer(this.spawn.x, this.spawn.y);
    this.camera = { x: clamp(this.player.x - this.view.w * 0.35, 0, Math.max(0, this.level.width - this.view.w)), y: 0, shake: 0 };
    this.pulses = [];
    this.particles = [];
    this.dialog = null;
    this.toast = null;
    this.levelDeaths = 0;
    this.reveal = 0;
    this.chase = null;
    this.lastContextKey = '';
    this.accumulator = 0;
    this.lastFrame = performance.now();
    this.resetInputs();
    this.triggered = new Set();
    this.collectedThisRun = new Set();
    this.fade = 1;
    this.state = 'playing';
    this.save.lastLevel = index;
    this.persist();
    this.audio.setMood(this.level.id);
    this.ui.enterGame(this.level, this.save.settings);
    this.updateHUD(true);
  }

  makePlayer(x, y) {
    return {
      x, y, w: 46, h: 112, vx: 0, vy: 0, face: 1, onGround: false, groundMover: null,
      coyote: 0, jumpBuffer: 0, dropTimer: 0, crouch: false, pulseCooldown: 0, pulseAnim: 0,
      animTime: Math.random() * 4, stepClock: 0, landSquash: 0, dead: false, deathTimer: 0,
      interacting: false, hidden: false,
    };
  }

  restartCheckpoint() {
    if (!this.level) return;
    const cpIndex = this.save.checkpoints[this.level.id] || 0;
    const cp = this.level.checkpoints[clamp(cpIndex, 0, this.level.checkpoints.length - 1)];
    this.spawn = { x: cp?.x ?? this.level.spawn.x, y: (cp?.y ?? 620) - 112 };
    this.respawn(false);
    this.state = 'playing';
    this.ui.hidePause();
  }

  respawn(countDeath = true) {
    if (countDeath) {
      this.save.deaths++;
      this.levelDeaths++;
      this.persist();
    }
    this.player = this.makePlayer(this.spawn.x, this.spawn.y);
    this.camera.x = clamp(this.player.x - this.view.w * 0.35, 0, Math.max(0, this.level.width - this.view.w));
    this.level.watchers?.forEach(w => { w.alert = 0; w.stun = Math.max(w.stun, 1.2); w.lastSeen = false; });
    this.chase = this.level.id === 'dawn' && (this.save.checkpoints[this.level.id] || 0) >= 3
      ? { x: Math.max(0, this.spawn.x - 1050), speed: 175 } : null;
    this.fade = 1;
    this.ui.clearSubtitle();
  }

  die(reason = 'La señal se ha interrumpido.') {
    if (!this.player || this.player.dead || this.state !== 'playing') return;
    this.player.dead = true;
    this.player.deathTimer = 1.05;
    this.player.vx = 0;
    this.audio.play('death');
    this.camera.shake = this.save.settings.reducedShake ? 0 : 16;
    this.ui.death(reason);
    if (this.save.settings.haptics) navigator.vibrate?.([35, 35, 70]);
  }

  completeLevel() {
    if (this.state !== 'playing') return;
    const id = this.level.id;
    if (!this.save.completed.includes(id)) this.save.completed.push(id);
    const next = Math.min(LEVELS.length - 1, this.levelIndex + 1);
    this.save.unlocked = Math.max(this.save.unlocked, Math.min(LEVELS.length, this.levelIndex + 2));
    this.save.lastLevel = next;
    delete this.save.checkpoints[id];
    this.persist();
    this.audio.play('complete');
    this.state = 'chapterComplete';
    this.ui.showChapterComplete({
      level: this.level,
      next,
      final: this.levelIndex === LEVELS.length - 1,
      deaths: this.levelDeaths,
      time: this.level.time,
      memories: this.level.memories.filter(m => this.save.memories.includes(m.id)).length,
      totalMemories: this.level.memories.length,
    });
  }

  finish(endingId) {
    const ending = ENDINGS[endingId];
    if (!this.save.endings.includes(endingId)) this.save.endings.push(endingId);
    if (!this.save.completed.includes('dawn')) this.save.completed.push('dawn');
    this.persist();
    this.state = 'ending';
    this.audio.play('complete');
    this.ui.showEnding(ending, this.save);
  }

  fixedUpdate(dt) {
    if (this.state !== 'playing' || !this.level) return;
    const p = this.player;
    this.level.time += dt;
    this.save.playTime += dt;
    this.time += dt;
    this.fade = approach(this.fade, 0, dt * 1.7);
    this.camera.shake = approach(this.camera.shake, 0, dt * 24);
    this.reveal = Math.max(0, this.reveal - dt);

    if (p.dead) {
      p.deathTimer -= dt;
      this.updateParticles(dt);
      if (p.deathTimer <= 0) this.respawn(true);
      return;
    }

    this.updateMovers(dt);
    this.updateSwitches(dt);
    this.updatePlayer(dt);
    this.updateWatchers(dt);
    this.updateInteractions(dt);
    this.updateChase(dt);
    this.updateCamera(dt);
    this.updateParticles(dt);
    this.updateNarrative();
    this.audio.update();

    this.hudClock -= dt;
    const ctxNow = this.getContext();
    const ctxKey = ctxNow ? `${ctxNow.type}:${ctxNow.detail}:${ctxNow.label}` : '';
    if (this.hudClock <= 0 || ctxKey !== this.lastContextKey) {
      this.lastContextKey = ctxKey;
      this.updateHUD();
      this.hudClock = 0.1;
    }
  }

  updateMovers() {
    for (const m of this.level.movers || []) {
      const oldX = m.cx ?? m.x;
      const oldY = m.cy ?? m.y;
      const wave = Math.sin(this.level.time * m.speed + m.phase);
      m.cx = m.x + (m.axis === 'x' ? wave * m.range : 0);
      m.cy = m.y + (m.axis === 'y' ? wave * m.range : 0);
      m.dx = m.cx - oldX;
      m.dy = m.cy - oldY;
    }
  }

  updatePlayer(dt) {
    const p = this.player;
    p.animTime += dt;
    p.pulseCooldown = Math.max(0, p.pulseCooldown - dt);
    p.pulseAnim = Math.max(0, p.pulseAnim - dt);
    p.landSquash = Math.max(0, p.landSquash - dt * 3.8);
    p.dropTimer = Math.max(0, p.dropTimer - dt);
    p.jumpBuffer = Math.max(0, p.jumpBuffer - dt);
    p.coyote = p.onGround ? 0.13 : Math.max(0, p.coyote - dt);
    if (this.input.jumpPressed) p.jumpBuffer = 0.16;

    const wantsCrouch = this.input.down && p.onGround;
    if (wantsCrouch && !p.crouch) {
      p.y += p.h - 70;
      p.h = 70;
      p.crouch = true;
    } else if (!wantsCrouch && p.crouch) {
      const stand = { x: p.x + 3, y: p.y - 42, w: p.w - 6, h: 112 };
      if (!this.solids().some(s => overlap(stand, s))) {
        p.y -= 42;
        p.h = 112;
        p.crouch = false;
      }
    }

    if (p.groundMover) {
      const m = (this.level.movers || []).find(item => item.id === p.groundMover);
      if (m) { p.x += m.dx || 0; p.y += m.dy || 0; }
    }

    const axis = (this.input.right ? 1 : 0) - (this.input.left ? 1 : 0);
    const maxSpeed = p.crouch ? 115 : GAME.playerSpeed;
    if (axis) {
      p.face = axis;
      p.vx = approach(p.vx, axis * maxSpeed, (p.onGround ? 2100 : 1150) * dt);
    } else {
      p.vx = approach(p.vx, 0, (p.onGround ? 2400 : 420) * dt);
    }

    if (p.jumpBuffer > 0 && p.coyote > 0 && !p.crouch) {
      p.vy = -GAME.jumpSpeed;
      p.onGround = false;
      p.groundMover = null;
      p.coyote = 0;
      p.jumpBuffer = 0;
      this.audio.play('jump');
      this.dust(p.x + p.w / 2, p.y + p.h, 7);
    }
    if (!this.input.jump && p.vy < -210) p.vy += GAME.gravity * 1.25 * dt;
    p.vy = Math.min(p.vy + GAME.gravity * dt, 1050);

    if (this.input.down && this.input.jumpPressed) {
      p.dropTimer = 0.25;
      p.onGround = false;
      p.groundMover = null;
    }

    const wasGrounded = p.onGround;
    const impactVelocity = p.vy;
    p.x += p.vx * dt;
    for (const s of this.solids()) {
      if (!overlap(p, s)) continue;
      if (p.vx > 0) p.x = s.x - p.w;
      else if (p.vx < 0) p.x = s.x + s.w;
      p.vx = 0;
    }
    p.x = clamp(p.x, 0, this.level.width - p.w);

    const previousBottom = p.y + p.h;
    p.y += p.vy * dt;
    p.onGround = false;
    p.groundMover = null;
    if (p.vy >= 0) {
      for (const s of this.collisionPlatforms()) {
        if (!overlap(p, s)) continue;
        if (s.oneWay) {
          if (previousBottom > s.y + 12 + Math.max(0, -(s.dy || 0)) || p.dropTimer > 0) continue;
        }
        p.y = s.y - p.h;
        p.vy = 0;
        p.onGround = true;
        p.groundMover = s.moverId || null;
        break;
      }
    } else {
      for (const s of this.solids()) {
        if (!overlap(p, s)) continue;
        p.y = s.y + s.h;
        p.vy = 0;
        break;
      }
    }

    if (!wasGrounded && p.onGround && impactVelocity > 300) {
      p.landSquash = clamp(impactVelocity / 1100, 0.15, 0.55);
      this.audio.play('land', this.surfaceAt(p.x));
      this.dust(p.x + p.w / 2, p.y + p.h, Math.floor(impactVelocity / 130));
    }
    if (p.onGround && Math.abs(p.vx) > 50) {
      p.stepClock += Math.abs(p.vx) * dt;
      if (p.stepClock > (p.crouch ? 105 : 82)) {
        p.stepClock = 0;
        this.audio.play('step', this.surfaceAt(p.x));
      }
    } else p.stepClock = 35;

    p.hidden = p.crouch && (
      (this.level.shadows || []).some(s => overlap(p, s))
      || (this.level.covers || []).some(c => overlap(p, c))
    );
    if (this.input.pulsePressed) this.resonancePulse();
    if (p.y > 790) this.die('El agua negra devuelve la señal, pero no a Iria.');
  }

  surfaceAt(x) {
    const platform = this.level.platforms.find(p => x >= p.x && x <= p.x + p.w && !p.oneWay);
    return platform?.type || 'metal';
  }

  solids() {
    if (!this.level) return [];
    const result = this.level.platforms.filter(p => !p.oneWay).map(p => ({ ...p }));
    for (const b of this.level.bridges || []) {
      const open = b.open || 0;
      if (b.type === 'gate') {
        const remaining = b.h * (1 - open);
        if (remaining > 6) result.push({ x: b.x, y: b.y + b.h * open, w: b.w, h: remaining });
      }
    }
    return result;
  }

  collisionPlatforms() {
    const result = this.level.platforms.map(p => ({ ...p }));
    for (const b of this.level.bridges || []) {
      if ((b.open || 0) < 0.72) continue;
      if (b.type === 'bridge') result.push({ x: b.x, y: b.y, w: b.w * Math.min(1, b.open), h: b.h, oneWay: true });
    }
    for (const m of this.level.movers || []) {
      result.push({ x: m.cx ?? m.x, y: m.cy ?? m.y, w: m.w, h: m.h, oneWay: true, moverId: m.id, dy: m.dy || 0 });
    }
    if (this.reveal > 0) for (const e of this.level.echoes || []) result.push({ ...e, oneWay: true, echo: true });
    return result;
  }

  resonancePulse() {
    const p = this.player;
    if (p.pulseCooldown > 0 || p.dead) return;
    p.pulseCooldown = 0.9;
    p.pulseAnim = 0.62;
    const center = { x: p.x + p.w / 2, y: p.y + p.h / 2 };
    this.pulses.push({ x: center.x, y: center.y, r: 10, alpha: 1 });
    this.audio.play('pulse');
    this.camera.shake = this.save.settings.reducedShake ? 0 : 4;
    if (this.save.settings.haptics) navigator.vibrate?.(22);
    let affected = false;
    for (const s of this.level.switches) {
      const d = Math.hypot(center.x - s.x, center.y - (s.y - 38));
      if (d < 265) { this.activateSwitch(s, 'pulse'); affected = true; }
    }
    for (const w of this.level.watchers || []) {
      const d = Math.hypot(center.x - w.x, center.y - w.y);
      if (d < 330) {
        w.stun = 5;
        w.alert = Math.max(0, w.alert - 0.55);
        affected = true;
        this.burst(w.x, w.y, '#8de4d2', 10);
      }
    }
    if ((this.level.echoes || []).length) { this.reveal = 6; affected = true; }
    if (!affected) this.showToast('El diapasón devuelve una frecuencia limpia.', 1.8);
  }

  activateSwitch(s, source = 'use') {
    if (!s || s.cooldown > 0 || this.state !== 'playing') return;
    if (s.sequence) {
      const seq = this.level.sequences[s.sequence];
      if (!seq || seq.complete) return;
      if (seq.simultaneous) {
        s.active = true;
        s.timer = s.duration || 16;
        s.flash = 1;
        s.cooldown = 0.4;
        if (seq.order.every(id => this.level.switches.find(sw => sw.id === id)?.active)) {
          seq.complete = true;
          this.level.objective = s.sequence === 'choir-heart' ? 'El corazón del Coro está abierto. Sigue ascendiendo.' : this.level.objective;
          this.showToast('Las dos frecuencias se sostienen. El paso está abierto.', 4);
          this.audio.play('switch');
        } else {
          this.showToast(s.toast || `${s.label} activado.`, 2.5);
          this.audio.play('pulse');
        }
        return;
      }
      const expected = seq.order[seq.progress];
      if (s.id === expected) {
        seq.progress++;
        s.active = true;
        s.flash = 1;
        s.cooldown = 0.5;
        this.audio.play('switch');
        this.burst(s.x, s.y - 40, '#8de4d2', 8);
        if (seq.progress >= seq.order.length) {
          seq.complete = true;
          this.level.objective = 'La partitura ha cedido. Cruza la cámara del Coro.';
          this.showToast('La última nota encaja. La cerradura se abre.', 4);
        } else {
          this.showToast(`Nota correcta · ${s.label}`, 1.8);
        }
      } else {
        seq.progress = 0;
        for (const id of seq.order) {
          const other = this.level.switches.find(sw => sw.id === id);
          if (other) other.active = false;
        }
        s.cooldown = 0.7;
        this.showToast('La frase se rompe. El Coro exige III · I · II.', 3);
        this.audio.play('alert');
      }
      return;
    }

    s.active = true;
    s.timer = s.duration || 0;
    s.flash = 1;
    s.cooldown = 0.6;
    if (s.objective) this.level.objective = s.objective;
    if (s.toast) this.showToast(s.toast, 4);
    this.audio.play('switch');
    this.burst(s.x, s.y - 40, '#8de4d2', 12);
    if (s.id === 'dawn-release' && !this.chase) {
      this.chase = { x: Math.max(0, this.player.x - 1100), speed: 175 };
      this.camera.shake = this.save.settings.reducedShake ? 0 : 12;
    }
  }

  updateSwitches(dt) {
    for (const s of this.level.switches) {
      s.flash = Math.max(0, s.flash - dt * 2.2);
      s.cooldown = Math.max(0, s.cooldown - dt);
      if (s.mode === 'timed' && s.active) {
        s.timer -= dt;
        if (s.timer <= 0) {
          s.active = false;
          s.timer = 0;
          if (s.sequence && this.level.sequences[s.sequence]?.complete) continue;
          this.showToast(`${s.label}: la presión ha cedido.`, 2.4);
        }
      }
    }
    for (const b of this.level.bridges || []) {
      let target = 0;
      if (b.sequence) target = this.level.sequences[b.sequence]?.complete ? 1 : 0;
      else if (b.requires) target = b.requires.every(id => this.level.switches.find(s => s.id === id)?.active) ? 1 : 0;
      else target = this.level.switches.find(s => s.id === b.switch)?.active ? 1 : 0;
      b.open = approach(b.open || 0, target, dt * (b.type === 'gate' ? 0.65 : 0.9));
    }
  }

  updateWatchers(dt) {
    const p = this.player;
    const pc = { x: p.x + p.w / 2, y: p.y + p.h * 0.42 };
    for (const w of this.level.watchers || []) {
      w.phase += dt;
      if (w.stun > 0) {
        w.stun -= dt;
        w.alert = Math.max(0, w.alert - dt * 0.5);
        continue;
      }
      const oldX = w.x;
      if (w.alert < 0.65) {
        w.x += w.dir * 48 * dt;
        if (w.x < w.minX) { w.x = w.minX; w.dir = 1; }
        if (w.x > w.maxX) { w.x = w.maxX; w.dir = -1; }
      }
      w.vx = (w.x - oldX) / Math.max(dt, 0.001);
      if (Math.abs(w.vx) > 2) w.dir = Math.sign(w.vx);
      w.y = w.baseY + Math.sin(w.phase * 2.1) * 8;
      const dx = pc.x - w.x;
      const dy = pc.y - w.y;
      const dist = Math.hypot(dx, dy);
      const inFront = Math.sign(dx) === w.dir || Math.abs(dx) < 45;
      const clear = !(this.level.covers || []).some(c => lineIntersectsRect(w.x, w.y, pc.x, pc.y, c));
      const seen = dist < (w.range || 360) && Math.abs(dy) < 145 && inFront && clear && !p.hidden;
      if (seen) {
        const proximity = dist < 145 ? 1.35 : 0.72;
        w.alert = clamp(w.alert + dt * proximity * (p.crouch ? 0.72 : 1), 0, 1.15);
        if (!w.lastSeen && w.alert > 0.18) this.audio.play('alert');
        w.lastSeen = true;
      } else {
        w.alert = Math.max(0, w.alert - dt * 0.34);
        if (w.alert <= 0) w.lastSeen = false;
      }
      if (w.alert >= 1) {
        this.die('El celador ha fijado tu frecuencia. Permanece agachada tras las sombras.');
        break;
      }
    }
  }

  updateInteractions(dt) {
    const p = this.player;
    const center = { x: p.x + p.w / 2, y: p.y + p.h / 2 };
    p.interacting = false;
    for (const m of this.level.memories || []) {
      if (this.save.memories.includes(m.id) || this.collectedThisRun.has(m.id)) continue;
      if (Math.hypot(center.x - m.x, center.y - m.y) < 66) {
        this.collectedThisRun.add(m.id);
        if (!this.save.memories.includes(m.id)) this.save.memories.push(m.id);
        this.persist();
        this.audio.play('memory');
        this.burst(m.x, m.y, '#f0c982', 20);
        this.showDialog('MEMORIA · ' + m.title, m.text, 7.5);
      }
    }

    const cpIndex = this.save.checkpoints[this.level.id] || 0;
    this.level.checkpoints.forEach((cp, index) => {
      if (index > cpIndex && Math.abs((p.x + p.w / 2) - cp.x) < 65 && Math.abs((p.y + p.h) - cp.y) < 130) {
        this.save.checkpoints[this.level.id] = index;
        this.spawn = { x: cp.x, y: cp.y - 112 };
        this.persist();
        this.audio.play('checkpoint');
        this.showToast('Punto de resonancia sincronizado.', 2.8);
        this.burst(cp.x, cp.y - 65, '#8de4d2', 15);
      }
    });

    if (this.input.interactPressed) {
      const context = this.getContext();
      if (context?.type === 'switch') this.activateSwitch(context.target, 'use');
      else if (context?.type === 'exit') {
        if (this.level.exit.core) this.openCoreChoice();
        else this.completeLevel();
      }
    }
  }

  getContext() {
    if (!this.level || !this.player) return null;
    const p = this.player;
    const center = { x: p.x + p.w / 2, y: p.y + p.h / 2 };
    let nearest = null;
    let best = 100;
    for (const s of this.level.switches) {
      const d = Math.hypot(center.x - s.x, center.y - (s.y - 35));
      if (d < best) { best = d; nearest = { type: 'switch', target: s, label: s.active ? 'PULSAR' : 'ACTIVAR', detail: s.label }; }
    }
    const e = this.level.exit;
    if (e && overlap(p, { x: e.x - 25, y: e.y - 20, w: e.w + 50, h: e.h + 30 })) {
      return { type: 'exit', target: e, label: e.core ? 'ESCUCHAR' : 'ABRIR', detail: e.label };
    }
    return nearest;
  }

  openCoreChoice() {
    if (this.state !== 'playing') return;
    this.state = 'choice';
    const allMemories = LEVELS.every(level => level.memories.every(m => this.save.memories.includes(m.id)));
    this.ui.showCoreChoice({ allMemories, endings: ENDINGS, onChoose: id => this.finish(id) });
  }

  updateChase(dt) {
    if (!this.chase) return;
    const atCoreThreshold = this.player.x >= 5540 && this.player.y <= 300;
    if (!atCoreThreshold || this.chase.x < 5440) {
      this.chase.x += this.chase.speed * dt;
      this.chase.speed = Math.min(245, this.chase.speed + dt * 1.6);
      if (atCoreThreshold) this.chase.x = Math.min(this.chase.x, 5440);
    }
    if (this.player.x + this.player.w < this.chase.x) this.die('El pozo se cerró detrás de Iria. La resonancia se perdió entre los escombros.');
    if (Math.random() < dt * 20) {
      this.particles.push({
        type: 'debris', x: this.chase.x + Math.random() * 100, y: Math.random() * 580,
        vx: 100 + Math.random() * 180, vy: -40 + Math.random() * 100, life: 1.5, maxLife: 1.5,
        size: 3 + Math.random() * 9, color: '#b69b78',
      });
    }
  }

  updateCamera(dt) {
    const p = this.player;
    const lookAhead = p.face * clamp(Math.abs(p.vx) * 0.35, 0, 100);
    const target = clamp(p.x + p.w / 2 - this.view.w * 0.43 + lookAhead, 0, Math.max(0, this.level.width - this.view.w));
    this.camera.x = lerp(this.camera.x, target, 1 - Math.pow(0.0008, dt));
  }

  updateNarrative() {
    for (const t of this.level.triggers || []) {
      if (!this.triggered.has(t.id) && this.player.x >= t.x) {
        this.triggered.add(t.id);
        this.showDialog(t.speaker, t.text, t.duration || 4.5);
      }
    }
    if (this.dialog) {
      this.dialog.time -= 1 / 60;
      if (this.dialog.time <= 0) { this.dialog = null; this.ui.clearSubtitle(); }
    }
    if (this.toast) {
      this.toast.time -= 1 / 60;
      if (this.toast.time <= 0) { this.toast = null; this.ui.clearToast(); }
    }
  }

  showDialog(speaker, text, duration = 4.5) {
    this.dialog = { speaker, text, time: duration };
    this.ui.showSubtitle(speaker, text);
  }

  showToast(text, duration = 2.5) {
    this.toast = { text, time: duration };
    this.ui.showToast(text, duration);
  }

  dust(x, y, count = 5) {
    for (let i = 0; i < count; i++) this.particles.push({
      type: 'dust', x: x + (Math.random() - 0.5) * 35, y: y - Math.random() * 8,
      vx: (Math.random() - 0.5) * 80, vy: -20 - Math.random() * 60,
      life: 0.5 + Math.random() * 0.5, maxLife: 1, size: 3 + Math.random() * 7, color: '#b8b5a5',
    });
  }

  burst(x, y, color, count = 10) {
    for (let i = 0; i < count; i++) {
      const angle = Math.random() * Math.PI * 2;
      const speed = 30 + Math.random() * 130;
      this.particles.push({
        type: 'spark', x, y, vx: Math.cos(angle) * speed, vy: Math.sin(angle) * speed,
        life: 0.5 + Math.random(), maxLife: 1.5, size: 1 + Math.random() * 3, color,
      });
    }
  }

  updateParticles(dt) {
    for (const p of this.particles) {
      p.life -= dt;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      if (p.type === 'dust') { p.vx *= 0.96; p.vy -= 4 * dt; p.size += dt * 7; }
      else if (p.type === 'debris') p.vy += 180 * dt;
      else { p.vx *= 0.985; p.vy *= 0.985; }
    }
    this.particles = this.particles.filter(p => p.life > 0);
    for (const pulse of this.pulses) { pulse.r += dt * 520; pulse.alpha -= dt * 1.15; }
    this.pulses = this.pulses.filter(p => p.alpha > 0);
  }

  updateHUD(force = false) {
    if (!this.level) return;
    const maxAlert = Math.max(0, ...(this.level.watchers || []).map(w => w.alert || 0));
    this.ui.updateHUD({
      chapter: `${this.level.number} · ${this.level.name}`,
      place: this.level.place,
      objective: this.level.objective,
      resonance: 1 - this.player.pulseCooldown / 0.9,
      alert: clamp(maxAlert, 0, 1),
      memories: this.level.memories.filter(m => this.save.memories.includes(m.id)).length,
      totalMemories: this.level.memories.length,
      context: this.getContext(),
      chase: this.chase ? Math.max(0, Math.round(this.player.x - this.chase.x)) : null,
      hidden: this.player.hidden,
      force,
    });
  }

  frame(now) {
    const elapsed = Math.min(0.1, (now - this.lastFrame) / 1000 || 0);
    this.lastFrame = now;
    if (this.state === 'playing') {
      this.accumulator += elapsed;
      let steps = 0;
      while (this.accumulator >= 1 / 60 && steps < 6) {
        this.fixedUpdate(1 / 60);
        // Las pulsaciones se consumen una sola vez y únicamente cuando hubo
        // simulación. En pantallas de 90/120/240 Hz no deben perderse entre frames.
        if (steps === 0) this.clearPressed();
        this.accumulator += -1 / 60;
        steps++;
      }
    } else {
      this.time += elapsed;
      this.audio.update();
    }
    this.render();
    requestAnimationFrame(next => this.frame(next));
  }

  start() {
    requestAnimationFrame(now => { this.lastFrame = now; this.frame(now); });
  }
}
