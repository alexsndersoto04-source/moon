import test from 'node:test';
import assert from 'node:assert/strict';
import { GAME, LEVELS } from '../src/js/data.js';

function discreteMaxJumpHeight() {
  const dt = 1 / 60;
  let y = 0;
  let vy = -GAME.jumpSpeed;
  let minY = 0;
  for (let i = 0; i < 90; i++) {
    vy = Math.min(vy + GAME.gravity * dt, 1050);
    y += vy * dt;
    if (y < minY) minY = y;
  }
  return -minY;
}

const DISCRETE_JUMP_HEIGHT = discreteMaxJumpHeight();

function surfaces(level) {
  const result = level.platforms.map((p, i) => ({ ...p, id: `platform-${i}` }));
  for (const b of level.bridges || []) if (b.type === 'bridge') result.push({ ...b, id: b.id });
  for (const m of level.movers || []) result.push({ ...m, id: m.id });
  for (const [i, e] of (level.echoes || []).entries()) result.push({ ...e, id: `echo-${i}` });
  return result;
}

function horizontalGap(a, b) {
  return Math.max(0, b.x - (a.x + a.w), a.x - (b.x + b.w));
}

function canReach(a, b) {
  const gap = horizontalGap(a, b);
  if (gap === 0 && a.y === b.y) return true;
  const height = a.y - b.y;
  const { gravity: g, jumpSpeed: v, playerSpeed } = GAME;
  // Exigir un margen de al menos 12 px bajo la altura discreta del motor a 60 Hz.
  if (height > DISCRETE_JUMP_HEIGHT - 12) return false;
  const discriminant = v * v - 2 * g * height;
  if (discriminant < 0) return false;
  const descendingTime = (v + Math.sqrt(discriminant)) / g;
  return descendingTime * playerSpeed >= gap;
}

for (const level of LEVELS) {
  test(`${level.id}: todas las superficies, interruptores, recuerdos y salida son alcanzables`, () => {
    const all = surfaces(level);
    const start = all.find(s => s.x === 0 && !s.oneWay);
    assert.ok(start, 'Falta suelo inicial');
    const reached = new Set([start.id]);
    let changed = true;
    while (changed) {
      changed = false;
      for (const a of all.filter(s => reached.has(s.id))) {
        for (const b of all) {
          if (!reached.has(b.id) && canReach(a, b)) {
            reached.add(b.id);
            changed = true;
          }
        }
      }
    }
    const unreachable = all.filter(s => !reached.has(s.id)).map(s => s.id);
    assert.deepEqual(unreachable, [], `Superficies inalcanzables: ${unreachable.join(', ')}`);

    for (const s of level.switches) {
      const support = all.find(surf =>
        reached.has(surf.id) &&
        Math.abs(s.y - surf.y) <= 1 &&
        s.x >= surf.x + 12 &&
        s.x <= surf.x + surf.w - 12
      );
      assert.ok(support, `Interruptor mal apoyado o inalcanzable: ${s.id} (${s.x}, ${s.y})`);
    }

    for (const cp of level.checkpoints) {
      const support = all.find(surf =>
        !surf.oneWay &&
        reached.has(surf.id) &&
        Math.abs(cp.y - surf.y) <= 1 &&
        cp.x >= surf.x &&
        cp.x <= surf.x + surf.w
      );
      assert.ok(support, `Checkpoint mal apoyado: (${cp.x}, ${cp.y})`);
    }

    for (const memory of level.memories) {
      const supportingSurface = all.some(s =>
        reached.has(s.id) &&
        memory.x >= s.x - 50 && memory.x <= s.x + s.w + 50 &&
        Math.abs(memory.y - (s.y - 58)) < 100
      );
      assert.ok(supportingSurface, `Recuerdo sin plataforma accesible: ${memory.id}`);
    }

    const exitCenter = level.exit.x + level.exit.w / 2;
    const exitBottom = level.exit.y + level.exit.h;
    const exitSupport = all.some(s =>
      reached.has(s.id) &&
      exitCenter >= s.x &&
      exitCenter <= s.x + s.w &&
      Math.abs(exitBottom - s.y) <= 2
    );
    assert.ok(exitSupport, `Salida mal apoyada en ${level.id}`);
  });
}
