import test from 'node:test';
import assert from 'node:assert/strict';
import { GAME, LEVELS } from '../src/js/data.js';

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
  if (height > (v * v) / (2 * g) - 4) return false;
  const discriminant = v * v - 2 * g * height;
  if (discriminant < 0) return false;
  // Las plataformas finas son one-way: se puede atravesarlas desde abajo y
  // caer sobre ellas en la rama descendente del salto.
  const descendingTime = (v + Math.sqrt(discriminant)) / g;
  return descendingTime * playerSpeed >= gap;
}

for (const level of LEVELS) {
  test(`${level.id}: todas las superficies y recuerdos son alcanzables`, () => {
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

    for (const memory of level.memories) {
      const supportingSurface = all.some(s =>
        reached.has(s.id) &&
        memory.x >= s.x - 50 && memory.x <= s.x + s.w + 50 &&
        Math.abs(memory.y - (s.y - 58)) < 100
      );
      assert.ok(supportingSurface, `Recuerdo sin plataforma accesible: ${memory.id}`);
    }
  });
}
