import { clamp, lerp } from './game.js';

export function installRenderer(Game) {
  Object.assign(Game.prototype, {
    render() {
      const ctx = this.ctx;
      const { w, h, scale, dpr } = this.view;
      ctx.setTransform(dpr * scale, 0, 0, dpr * scale, 0, 0);
      ctx.fillStyle = '#05090d';
      ctx.fillRect(0, 0, w, h);
      if (!this.level || this.state === 'title') {
        this.drawBackground('city', this.time * 5);
        this.drawTitleAtmosphere();
        return;
      }

      const shake = this.camera.shake || 0;
      const sx = shake ? (Math.random() - 0.5) * shake : 0;
      const sy = shake ? (Math.random() - 0.5) * shake * 0.55 : 0;
      this.drawBackground(this.level.id, this.camera.x);
      ctx.save();
      ctx.translate(-this.camera.x + sx, sy);
      this.drawDecor(true);
      this.drawShadows();
      this.drawEchoes();
      this.drawPlatforms();
      this.drawBridges();
      this.drawMovers();
      this.drawCheckpoints();
      this.drawSwitches();
      this.drawMemories();
      this.drawExit();
      this.drawWatchers();
      this.drawPlayer();
      this.drawCovers();
      this.drawParticles();
      this.drawPulses();
      this.drawChase();
      this.drawDecor(false);
      ctx.restore();
      this.drawWeather();
      this.drawGrade();
      if (this.player?.dead) {
        ctx.fillStyle = `rgba(110,20,25,${clamp(0.35 - this.player.deathTimer * 0.2, 0.08, 0.3)})`;
        ctx.fillRect(0, 0, w, h);
      }
      if (this.fade > 0) {
        ctx.fillStyle = `rgba(3,7,10,${clamp(this.fade, 0, 1)})`;
        ctx.fillRect(0, 0, w, h);
      }
    },

    drawBackground(id, cameraX) {
      const ctx = this.ctx;
      const img = this.assets.backgrounds[id] || this.assets.backgrounds.city;
      const { w, h } = this.view;
      if (!img) return;
      const sourceRatio = img.width / img.height;
      const viewRatio = w / h;
      let sw = img.width;
      let sh = img.height;
      if (sourceRatio > viewRatio) sw = img.height * viewRatio;
      else sh = img.width / viewRatio;
      const travel = Math.max(0, img.width - sw);
      const levelWidth = this.level?.width || 6000;
      const progress = clamp(cameraX / Math.max(1, levelWidth - w), 0, 1);
      const sx = travel * (this.level ? progress * 0.82 : 0.3 + Math.sin(this.time * 0.035) * 0.06);
      const sy = (img.height - sh) * 0.48;
      ctx.drawImage(img, sx, sy, sw, sh, 0, 0, w, h);
      const shade = ctx.createLinearGradient(0, 0, 0, h);
      shade.addColorStop(0, 'rgba(3,8,13,.30)');
      shade.addColorStop(0.55, 'rgba(4,9,12,.06)');
      shade.addColorStop(1, 'rgba(2,5,8,.68)');
      ctx.fillStyle = shade;
      ctx.fillRect(0, 0, w, h);
    },

    drawTitleAtmosphere() {
      const ctx = this.ctx;
      const { w, h } = this.view;
      const glow = ctx.createRadialGradient(w * 0.72, h * 0.48, 5, w * 0.72, h * 0.48, h * 0.65);
      glow.addColorStop(0, 'rgba(62,142,145,.13)');
      glow.addColorStop(0.5, 'rgba(12,35,43,.06)');
      glow.addColorStop(1, 'rgba(0,0,0,.52)');
      ctx.fillStyle = glow;
      ctx.fillRect(0, 0, w, h);
      ctx.strokeStyle = 'rgba(160,215,214,.08)';
      ctx.lineWidth = 1;
      for (let i = 0; i < 9; i++) {
        const y = (i * 97 + this.time * 8) % h;
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.bezierCurveTo(w * 0.3, y + 15, w * 0.7, y - 12, w, y + 4);
        ctx.stroke();
      }
    },

    visible(x, w = 0, margin = 180) {
      return x + w > this.camera.x - margin && x < this.camera.x + this.view.w + margin;
    },

    drawDecor(back) {
      const ctx = this.ctx;
      for (const d of this.level.decor || []) {
        if (back === false) continue;
        if (!this.visible(d.x, 100)) continue;
        if (d.type === 'sign') {
          ctx.save();
          ctx.translate(d.x, d.y);
          ctx.fillStyle = 'rgba(7,13,17,.82)';
          ctx.fillRect(0, 0, Math.max(105, d.text.length * 10 + 28), 34);
          ctx.strokeStyle = 'rgba(155,197,192,.25)';
          ctx.strokeRect(0.5, 0.5, Math.max(105, d.text.length * 10 + 28) - 1, 33);
          ctx.fillStyle = 'rgba(188,211,199,.72)';
          ctx.font = '600 13px "Segoe UI", sans-serif';
          ctx.letterSpacing = '2px';
          ctx.fillText(d.text, 14, 22);
          ctx.restore();
        } else if (d.type === 'glyph') {
          ctx.save();
          ctx.translate(d.x, d.y);
          ctx.fillStyle = 'rgba(109,221,204,.55)';
          ctx.shadowColor = '#66d6c5';
          ctx.shadowBlur = 18;
          ctx.font = '34px Georgia, serif';
          ctx.fillText(d.text, 0, 0);
          ctx.restore();
        }
      }
      if (!back) return;
      // Infraestructura lejana: tuberías, cableado y respiraderos.
      const spacing = this.level.id === 'choir' ? 530 : 670;
      const start = Math.floor((this.camera.x - 200) / spacing) * spacing;
      for (let x = start; x < this.camera.x + this.view.w + 300; x += spacing) {
        const seed = Math.abs(Math.sin(x * 0.017));
        const y = 130 + seed * 180;
        ctx.strokeStyle = 'rgba(8,14,18,.58)';
        ctx.lineWidth = 14 + seed * 10;
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.bezierCurveTo(x + 30, y * 0.35, x - 45, y * 0.7, x + 8, y + 150);
        ctx.stroke();
        ctx.strokeStyle = 'rgba(138,163,159,.10)';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(x + 50, 0);
        ctx.quadraticCurveTo(x + 75, y, x + 30, y + 230);
        ctx.stroke();
        ctx.fillStyle = 'rgba(4,9,12,.48)';
        ctx.fillRect(x + 105, y + 55, 70, 110);
        for (let slat = 0; slat < 5; slat++) ctx.fillRect(x + 112, y + 70 + slat * 17, 56, 5);
      }
    },

    drawPlatforms() {
      const ctx = this.ctx;
      for (const p of this.level.platforms) {
        if (!this.visible(p.x, p.w)) continue;
        const colors = {
          concrete: ['#394147', '#20282d', '#11171b'],
          stone: ['#3b4643', '#222d2c', '#111918'],
          ceramic: ['#415054', '#253237', '#11191d'],
          rust: ['#554b40', '#302b27', '#171615'],
          metal: ['#4d5b5e', '#273236', '#151c20'],
        };
        const palette = colors[p.type] || colors.metal;
        const gradient = ctx.createLinearGradient(0, p.y, 0, p.y + p.h);
        gradient.addColorStop(0, palette[0]);
        gradient.addColorStop(0.12, palette[1]);
        gradient.addColorStop(1, palette[2]);
        ctx.fillStyle = gradient;
        ctx.fillRect(p.x, p.y, p.w, p.h);
        ctx.fillStyle = p.type === 'rust' ? '#8a7355' : '#77878a';
        ctx.globalAlpha = 0.5;
        ctx.fillRect(p.x, p.y, p.w, 4);
        ctx.globalAlpha = 1;
        if (!p.oneWay) {
          ctx.fillStyle = 'rgba(4,8,10,.22)';
          for (let x = p.x + 34; x < p.x + p.w; x += 110) {
            const depth = 26 + Math.abs(Math.sin(x * 0.031)) * Math.min(80, p.h - 26);
            ctx.fillRect(x, p.y + 15, 5, depth);
          }
        } else {
          ctx.fillStyle = '#12191c';
          ctx.fillRect(p.x + 10, p.y + 10, p.w - 20, 8);
          for (let x = p.x + 24; x < p.x + p.w - 10; x += 62) {
            ctx.beginPath();
            ctx.arc(x, p.y + 15, 3, 0, Math.PI * 2);
            ctx.fillStyle = '#93a09d';
            ctx.fill();
          }
          ctx.fillStyle = 'rgba(122,161,159,.3)';
          ctx.fillRect(p.x + 18, p.y + 3, p.w - 36, 2);
        }
      }
    },

    drawBridges() {
      const ctx = this.ctx;
      for (const b of this.level.bridges || []) {
        if (!this.visible(b.x, b.w)) continue;
        const open = b.open || 0;
        if (b.type === 'gate') {
          const h = b.h * (1 - open);
          if (h <= 1) continue;
          const y = b.y + b.h * open;
          const gradient = ctx.createLinearGradient(b.x, 0, b.x + b.w, 0);
          gradient.addColorStop(0, '#151d21');
          gradient.addColorStop(0.5, '#556166');
          gradient.addColorStop(1, '#131a1e');
          ctx.fillStyle = gradient;
          ctx.fillRect(b.x, y, b.w, h);
          ctx.fillStyle = 'rgba(174,193,187,.35)';
          for (let yy = y + 14; yy + 3 < y + h; yy += 28) ctx.fillRect(b.x + 5, yy, b.w - 10, 3);
          if (h > 26) {
            ctx.fillStyle = open > 0.85 ? '#82d8c7' : '#d09a58';
            ctx.shadowColor = ctx.fillStyle;
            ctx.shadowBlur = 12;
            ctx.fillRect(b.x + b.w / 2 - 2, y + 10, 4, Math.min(20, h - 14));
            ctx.shadowBlur = 0;
          }
        } else {
          const width = b.w * open;
          if (width <= 1) continue;
          ctx.fillStyle = '#29363a';
          ctx.fillRect(b.x, b.y, width, b.h);
          ctx.fillStyle = '#738487';
          ctx.fillRect(b.x, b.y, width, 3);
          ctx.strokeStyle = 'rgba(152,177,173,.4)';
          ctx.lineWidth = 2;
          for (let x = b.x + 12; x < b.x + width; x += 30) {
            ctx.beginPath(); ctx.moveTo(x, b.y + 5); ctx.lineTo(x - 12, b.y + b.h - 3); ctx.stroke();
          }
        }
      }
    },

    drawMovers() {
      const ctx = this.ctx;
      for (const m of this.level.movers || []) {
        const x = m.cx ?? m.x;
        const y = m.cy ?? m.y;
        if (!this.visible(x, m.w)) continue;
        ctx.strokeStyle = 'rgba(14,20,23,.7)';
        ctx.lineWidth = 5;
        ctx.beginPath(); ctx.moveTo(x + 18, y); ctx.lineTo(x + 18, 0); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(x + m.w - 18, y); ctx.lineTo(x + m.w - 18, 0); ctx.stroke();
        const g = ctx.createLinearGradient(0, y, 0, y + m.h);
        g.addColorStop(0, '#83918e'); g.addColorStop(0.2, '#3c494b'); g.addColorStop(1, '#161e21');
        ctx.fillStyle = g;
        ctx.fillRect(x, y, m.w, m.h);
        ctx.fillStyle = '#d0a15f';
        ctx.shadowColor = '#d0a15f'; ctx.shadowBlur = 10;
        ctx.fillRect(x + 10, y + 6, 22, 3);
        ctx.shadowBlur = 0;
      }
    },

    drawShadows() {
      const ctx = this.ctx;
      for (const s of this.level.shadows || []) {
        if (!this.visible(s.x, s.w)) continue;
        const g = ctx.createLinearGradient(0, s.y, 0, s.y + s.h);
        g.addColorStop(0, 'rgba(2,6,9,0)');
        g.addColorStop(0.35, 'rgba(2,6,9,.52)');
        g.addColorStop(1, 'rgba(1,4,7,.82)');
        ctx.fillStyle = g;
        ctx.fillRect(s.x, s.y, s.w, s.h);
        const side = ctx.createLinearGradient(s.x, 0, s.x + s.w, 0);
        side.addColorStop(0, 'rgba(4,9,12,0)');
        side.addColorStop(0.15, 'rgba(4,9,12,.35)');
        side.addColorStop(0.85, 'rgba(4,9,12,.35)');
        side.addColorStop(1, 'rgba(4,9,12,0)');
        ctx.fillStyle = side;
        ctx.fillRect(s.x, s.y + 20, s.w, s.h - 20);
      }
    },

    drawCovers() {
      const ctx = this.ctx;
      const p = this.player;
      for (const c of this.level.covers || []) {
        if (!this.visible(c.x, c.w)) continue;
        const behind = p && p.x + p.w > c.x && p.x < c.x + c.w && p.y + p.h > c.y && p.y < c.y + c.h;
        ctx.save();
        ctx.globalAlpha = behind ? 0.56 : 0.94;
        if (c.type === 'pipes') {
          const cols = 3;
          const pipeW = Math.floor((c.w - 16) / cols);
          for (let i = 0; i < cols; i++) {
            const px = c.x + 8 + i * pipeW;
            const g = ctx.createLinearGradient(px, 0, px + pipeW - 6, 0);
            g.addColorStop(0, '#141c20');
            g.addColorStop(0.42, '#415055');
            g.addColorStop(1, '#0e1417');
            ctx.fillStyle = g;
            ctx.fillRect(px, c.y, pipeW - 6, c.h);
            ctx.fillStyle = '#5f7074';
            ctx.fillRect(px - 2, c.y + 18 + i * 16, pipeW - 2, 7);
            ctx.fillRect(px - 2, c.y + c.h - 28, pipeW - 2, 7);
          }
          ctx.strokeStyle = 'rgba(139,217,202,.22)';
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.arc(c.x + c.w * 0.5, c.y + c.h * 0.44, 13, 0, Math.PI * 2);
          ctx.stroke();
        } else {
          const g = ctx.createLinearGradient(c.x, 0, c.x + c.w, 0);
          g.addColorStop(0, '#12191e');
          g.addColorStop(0.55, '#2b363c');
          g.addColorStop(1, '#0e1418');
          ctx.fillStyle = g;
          ctx.fillRect(c.x, c.y, c.w, c.h);
          ctx.strokeStyle = 'rgba(145,180,178,.28)';
          ctx.lineWidth = 2;
          ctx.strokeRect(c.x + 1, c.y + 1, c.w - 2, c.h - 2);
          ctx.fillStyle = 'rgba(6,11,14,.62)';
          for (let i = 0; i < 4; i++) ctx.fillRect(c.x + 14, c.y + 18 + i * 11, c.w - 28, 4);
          ctx.fillStyle = '#7bd3c3';
          ctx.fillRect(c.x + c.w - 20, c.y + 12, 5, 5);
        }
        ctx.restore();
      }
    },

    drawEchoes() {
      if (!this.level.echoes?.length) return;
      const ctx = this.ctx;
      const alpha = this.reveal > 0 ? clamp(this.reveal, 0, 1) * 0.75 : 0.08 + Math.sin(this.time * 2) * 0.025;
      for (const e of this.level.echoes) {
        if (!this.visible(e.x, e.w)) continue;
        ctx.save();
        ctx.globalAlpha = alpha;
        ctx.strokeStyle = '#83ded1';
        ctx.fillStyle = 'rgba(67,158,153,.22)';
        ctx.shadowColor = '#70d8ca';
        ctx.shadowBlur = this.reveal > 0 ? 20 : 6;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(e.x, e.y + 5);
        for (let x = 0; x <= e.w; x += 12) ctx.lineTo(e.x + x, e.y + Math.sin(x * 0.08 + this.time * 3) * 3);
        ctx.lineTo(e.x + e.w, e.y + e.h);
        ctx.lineTo(e.x, e.y + e.h);
        ctx.closePath();
        ctx.fill(); ctx.stroke();
        ctx.restore();
      }
    },

    drawSwitches() {
      const ctx = this.ctx;
      for (const s of this.level.switches) {
        if (!this.visible(s.x - 40, 80)) continue;
        const active = s.active || this.level.sequences?.[s.sequence]?.complete;
        ctx.save();
        ctx.translate(s.x, s.y);
        ctx.fillStyle = '#1a2427';
        ctx.fillRect(-22, -16, 44, 16);
        ctx.fillStyle = '#536165';
        ctx.fillRect(-15, -53, 30, 39);
        ctx.strokeStyle = active ? '#91e5d5' : '#7d8e8e';
        ctx.lineWidth = 4;
        ctx.shadowColor = '#74d8c7';
        ctx.shadowBlur = active ? 22 + s.flash * 20 : s.flash * 20;
        ctx.beginPath(); ctx.moveTo(0, -48); ctx.lineTo(0, -78); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(0, -69); ctx.quadraticCurveTo(-20, -75, -18, -94); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(0, -69); ctx.quadraticCurveTo(20, -75, 18, -94); ctx.stroke();
        ctx.shadowBlur = 0;
        ctx.fillStyle = active ? '#a4eadc' : 'rgba(205,216,205,.72)';
        ctx.font = '600 12px "Segoe UI", sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText(s.label.toUpperCase(), 0, 16);
        if (s.mode === 'timed' && s.active) {
          ctx.fillStyle = 'rgba(0,0,0,.5)'; ctx.fillRect(-30, -112, 60, 5);
          ctx.fillStyle = '#e0b96f'; ctx.fillRect(-30, -112, 60 * clamp(s.timer / s.duration, 0, 1), 5);
        }
        ctx.restore();
      }
    },

    drawCheckpoints() {
      const ctx = this.ctx;
      const activeIndex = this.save.checkpoints[this.level.id] || 0;
      this.level.checkpoints.forEach((cp, index) => {
        if (!this.visible(cp.x - 30, 60)) return;
        const active = index <= activeIndex;
        ctx.save(); ctx.translate(cp.x, cp.y);
        ctx.strokeStyle = active ? '#8ad9ca' : '#526165';
        ctx.lineWidth = 3;
        ctx.shadowColor = '#77d9ca'; ctx.shadowBlur = active ? 16 : 0;
        ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(0, -64); ctx.stroke();
        ctx.beginPath(); ctx.arc(0, -69, 10 + Math.sin(this.time * 2 + index) * 2, 0, Math.PI * 2); ctx.stroke();
        if (active) {
          const g = ctx.createRadialGradient(0, -69, 0, 0, -69, 55);
          g.addColorStop(0, 'rgba(116,226,207,.20)'); g.addColorStop(1, 'rgba(116,226,207,0)');
          ctx.fillStyle = g; ctx.fillRect(-60, -130, 120, 120);
        }
        ctx.restore();
      });
    },

    drawMemories() {
      const ctx = this.ctx;
      for (const m of this.level.memories || []) {
        if (this.save.memories.includes(m.id) || !this.visible(m.x - 40, 80)) continue;
        const y = m.y + Math.sin(this.time * 1.8 + m.x) * 8;
        ctx.save(); ctx.translate(m.x, y);
        const glow = ctx.createRadialGradient(0, 0, 0, 0, 0, 55);
        glow.addColorStop(0, 'rgba(255,224,157,.50)'); glow.addColorStop(0.2, 'rgba(237,187,103,.20)'); glow.addColorStop(1, 'rgba(237,187,103,0)');
        ctx.fillStyle = glow; ctx.fillRect(-60, -60, 120, 120);
        ctx.rotate(this.time * 0.35);
        ctx.fillStyle = '#f5dda5';
        ctx.shadowColor = '#f0c374'; ctx.shadowBlur = 18;
        ctx.beginPath();
        ctx.moveTo(0, -13); ctx.bezierCurveTo(10, -5, 9, 9, 0, 15); ctx.bezierCurveTo(-9, 9, -10, -5, 0, -13);
        ctx.fill();
        ctx.strokeStyle = 'rgba(250,229,177,.45)'; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.ellipse(0, 0, 26, 11, 0, 0, Math.PI * 2); ctx.stroke();
        ctx.restore();
      }
    },

    drawExit() {
      const e = this.level.exit;
      if (!e || !this.visible(e.x - 50, e.w + 100)) return;
      const ctx = this.ctx;
      ctx.save(); ctx.translate(e.x, e.y);
      if (e.core) {
        const pulse = 1 + Math.sin(this.time * 2) * 0.06;
        ctx.translate(e.w / 2, e.h / 2);
        ctx.scale(pulse, pulse);
        const g = ctx.createRadialGradient(0, 0, 4, 0, 0, 105);
        g.addColorStop(0, 'rgba(226,246,218,.85)'); g.addColorStop(0.16, 'rgba(117,213,193,.40)'); g.addColorStop(1, 'rgba(86,182,170,0)');
        ctx.fillStyle = g; ctx.fillRect(-120, -120, 240, 240);
        ctx.strokeStyle = 'rgba(175,234,215,.7)'; ctx.lineWidth = 3;
        for (let i = 0; i < 3; i++) {
          ctx.save(); ctx.rotate(this.time * (i % 2 ? -0.22 : 0.16) + i);
          ctx.beginPath(); ctx.ellipse(0, 0, 38 + i * 14, 16 + i * 8, 0, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
        }
      } else {
        const g = ctx.createLinearGradient(0, 0, e.w, 0);
        g.addColorStop(0, 'rgba(54,83,84,.75)'); g.addColorStop(0.5, 'rgba(158,199,181,.45)'); g.addColorStop(1, 'rgba(34,55,58,.8)');
        ctx.fillStyle = g; ctx.fillRect(0, 0, e.w, e.h);
        ctx.strokeStyle = '#81978e'; ctx.lineWidth = 5; ctx.strokeRect(0, 0, e.w, e.h);
        ctx.fillStyle = '#d2d8bd'; ctx.font = '12px "Segoe UI", sans-serif'; ctx.textAlign = 'center';
        ctx.fillText(e.label.toUpperCase(), e.w / 2, -14);
      }
      ctx.restore();
    },

    drawWatchers() {
      const ctx = this.ctx;
      for (const w of this.level.watchers || []) {
        if (!this.visible(w.x - 220, 440)) continue;
        const range = w.range || 360;
        ctx.save(); ctx.translate(w.x, w.y);
        const alertColor = w.alert > 0.55 ? '224,124,82' : '222,185,111';
        if (w.stun <= 0) {
          const cone = ctx.createRadialGradient(0, 0, 10, 0, 0, range);
          cone.addColorStop(0, `rgba(${alertColor},${0.14 + w.alert * 0.13})`);
          cone.addColorStop(1, `rgba(${alertColor},0)`);
          ctx.fillStyle = cone;
          ctx.beginPath(); ctx.moveTo(0, 0);
          const start = w.dir > 0 ? -0.34 : Math.PI - 0.34;
          const end = w.dir > 0 ? 0.34 : Math.PI + 0.34;
          ctx.arc(0, 0, range, start, end); ctx.closePath(); ctx.fill();
        }
        ctx.scale(w.dir > 0 ? -1 : 1, 1);
        const bob = Math.sin(this.time * 3 + w.phase) * 4;
        if (w.stun > 0) ctx.globalAlpha = 0.7 + Math.sin(this.time * 20) * 0.18;
        ctx.drawImage(this.assets.watcher, -82, -54 + bob, 164, 109);
        ctx.restore();
        if (w.alert > 0.05) {
          ctx.fillStyle = 'rgba(0,0,0,.45)'; ctx.fillRect(w.x - 32, w.y - 75, 64, 5);
          ctx.fillStyle = w.alert > 0.65 ? '#e17d54' : '#e2c077'; ctx.fillRect(w.x - 32, w.y - 75, 64 * clamp(w.alert, 0, 1), 5);
        }
        if (w.stun > 0) {
          ctx.strokeStyle = 'rgba(125,229,211,.7)'; ctx.lineWidth = 2;
          ctx.beginPath(); ctx.arc(w.x, w.y, 36 + Math.sin(this.time * 5) * 5, 0, Math.PI * 1.5); ctx.stroke();
        }
      }
    },

    playerFrame() {
      const p = this.player;
      if (p.dead) return 12;
      if (p.pulseAnim > 0.25) return 15;
      if (p.crouch) return 8;
      if (!p.onGround) return p.vy < 0 ? 7 : 11;
      const speed = Math.abs(p.vx);
      if (speed > 40) {
        const cycle = [2, 0, 2, 1];
        return cycle[Math.floor(p.animTime * (speed > 220 ? 11 : 8)) % cycle.length];
      }
      return Math.floor(p.animTime * 0.8) % 5 === 0 ? 1 : 0;
    },

    drawPlayer() {
      const p = this.player;
      if (!p) return;
      const ctx = this.ctx;
      const frame = this.assets.frames[this.playerFrame()] || this.assets.frames[0];
      const speed = Math.abs(p.vx);
      if (p.onGround) {
        ctx.save();
        ctx.globalAlpha = 0.28;
        const shadow = ctx.createRadialGradient(p.x + p.w / 2, p.y + p.h + 3, 2, p.x + p.w / 2, p.y + p.h + 3, 48);
        shadow.addColorStop(0, 'rgba(0,0,0,.75)'); shadow.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = shadow; ctx.fillRect(p.x - 45, p.y + p.h - 10, p.w + 90, 28);
        ctx.restore();
      }
      ctx.save();
      const bob = p.onGround && speed > 40 ? Math.abs(Math.sin(p.animTime * (speed > 220 ? 11 : 8))) * -4 : 0;
      ctx.translate(p.x + p.w / 2, p.y + p.h + bob);
      ctx.scale(p.face, 1);
      if (!p.onGround) ctx.rotate(clamp(p.vy / 9000, -0.09, 0.11));
      else if (speed > 180) ctx.transform(1, 0, -0.045, 1, 0, 0);
      let squash = p.landSquash;
      let stretch = !p.onGround ? clamp(Math.abs(p.vy) / 9000, 0, 0.08) : 0;
      if (p.crouch) { ctx.scale(1.08, 0.76); ctx.translate(0, 4); }
      else ctx.scale(1 + squash * 0.15, 1 - squash * 0.22 + stretch);
      if (p.dead) ctx.globalAlpha = 0.45 + Math.sin(this.time * 28) * 0.3;
      const size = 156;
      ctx.drawImage(this.assets.sheet, frame.x, frame.y, frame.w, frame.h, -size / 2, -size + 10, size, size);
      if (p.pulseAnim > 0) {
        const glow = ctx.createRadialGradient(12, -64, 0, 12, -64, 30 + p.pulseAnim * 30);
        glow.addColorStop(0, `rgba(141,239,220,${p.pulseAnim})`); glow.addColorStop(1, 'rgba(141,239,220,0)');
        ctx.fillStyle = glow; ctx.fillRect(-50, -115, 130, 110);
      }
      ctx.restore();
      if (p.hidden) {
        ctx.fillStyle = 'rgba(140,208,199,.62)'; ctx.font = '11px "Segoe UI", sans-serif'; ctx.textAlign = 'center';
        ctx.fillText('OCULTA', p.x + p.w / 2, p.y - 20);
      }
    },

    drawParticles() {
      const ctx = this.ctx;
      for (const p of this.particles) {
        const alpha = clamp(p.life / Math.min(0.4, p.maxLife), 0, 1);
        ctx.save(); ctx.globalAlpha = alpha;
        if (p.type === 'spark') {
          ctx.fillStyle = p.color; ctx.shadowColor = p.color; ctx.shadowBlur = 9;
          ctx.beginPath(); ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2); ctx.fill();
        } else if (p.type === 'debris') {
          ctx.translate(p.x, p.y); ctx.rotate(p.x + this.time);
          ctx.fillStyle = p.color; ctx.fillRect(-p.size, -p.size * 0.35, p.size * 2, p.size * 0.7);
        } else {
          ctx.fillStyle = p.color; ctx.globalAlpha = alpha * 0.2;
          ctx.beginPath(); ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2); ctx.fill();
        }
        ctx.restore();
      }
    },

    drawPulses() {
      const ctx = this.ctx;
      for (const p of this.pulses) {
        ctx.save(); ctx.globalAlpha = clamp(p.alpha, 0, 1);
        ctx.strokeStyle = '#9be9dc'; ctx.shadowColor = '#77d9ca'; ctx.shadowBlur = 18;
        ctx.lineWidth = 3;
        ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2); ctx.stroke();
        ctx.globalAlpha *= 0.35; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.arc(p.x, p.y, p.r * 0.76 + 8, 0, Math.PI * 2); ctx.stroke();
        ctx.restore();
      }
    },

    drawChase() {
      if (!this.chase) return;
      const ctx = this.ctx;
      const x = this.chase.x;
      const g = ctx.createLinearGradient(x - 240, 0, x + 100, 0);
      g.addColorStop(0, 'rgba(4,6,8,0)'); g.addColorStop(0.7, 'rgba(11,12,13,.86)'); g.addColorStop(1, 'rgba(72,62,50,.85)');
      ctx.fillStyle = g; ctx.fillRect(x - 240, 0, 340, 720);
      ctx.strokeStyle = 'rgba(163,140,108,.35)'; ctx.lineWidth = 5;
      for (let i = 0; i < 8; i++) {
        const yy = (i * 107 + this.time * 130) % 720;
        ctx.beginPath(); ctx.moveTo(x - 80 + i * 13, yy); ctx.lineTo(x + 45, yy + 60); ctx.stroke();
      }
    },

    drawWeather() {
      const ctx = this.ctx;
      const { w, h } = this.view;
      const weather = this.level.weather;
      ctx.save();
      if (weather === 'rain') {
        ctx.strokeStyle = 'rgba(176,207,214,.20)'; ctx.lineWidth = 1.2;
        for (let i = 0; i < 95; i++) {
          const x = ((i * 173.7 + this.time * 260) % (w + 180)) - 90;
          const y = ((i * 97.3 + this.time * 690) % (h + 120)) - 60;
          ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x - 9, y + 26); ctx.stroke();
        }
      } else if (weather === 'drops') {
        ctx.strokeStyle = 'rgba(155,205,198,.18)';
        for (let i = 0; i < 35; i++) {
          const x = (i * 211.3) % w;
          const y = ((i * 131.7 + this.time * (180 + i % 4 * 30)) % (h + 100)) - 50;
          ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x, y + 14); ctx.stroke();
        }
      } else {
        const color = weather === 'ash' ? '211,192,155' : '152,205,194';
        for (let i = 0; i < 52; i++) {
          const x = (i * 193.1 + Math.sin(this.time * 0.4 + i) * 80 + this.time * (weather === 'ash' ? 24 : 4)) % w;
          const y = (i * 89.7 + this.time * (weather === 'ash' ? 42 : -8) + 720) % h;
          ctx.fillStyle = `rgba(${color},${0.08 + (i % 5) * 0.018})`;
          ctx.beginPath(); ctx.arc(x, y, 1 + i % 3, 0, Math.PI * 2); ctx.fill();
        }
      }
      ctx.restore();
    },

    drawGrade() {
      const ctx = this.ctx;
      const { w, h } = this.view;
      const vignette = ctx.createRadialGradient(w * 0.5, h * 0.47, h * 0.2, w * 0.5, h * 0.5, Math.max(w, h) * 0.72);
      vignette.addColorStop(0, 'rgba(0,0,0,0)');
      vignette.addColorStop(0.68, 'rgba(0,4,7,.10)');
      vignette.addColorStop(1, 'rgba(0,3,6,.66)');
      ctx.fillStyle = vignette; ctx.fillRect(0, 0, w, h);
      // Franja de luz volumétrica muy tenue.
      const glow = ctx.createLinearGradient(0, 0, w, h);
      glow.addColorStop(0, 'rgba(137,190,187,.035)');
      glow.addColorStop(0.5, 'rgba(0,0,0,0)');
      glow.addColorStop(1, 'rgba(202,154,92,.025)');
      ctx.fillStyle = glow; ctx.fillRect(0, 0, w, h);
    },
  });
}
