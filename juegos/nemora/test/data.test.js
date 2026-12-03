import test from 'node:test';
import assert from 'node:assert/strict';
import { GAME, LEVELS, ENDINGS } from '../src/js/data.js';

const ids = new Set();
const memoryIds = new Set();

test('la campaña tiene cuatro capítulos y tres finales', () => {
  assert.equal(LEVELS.length, 4);
  assert.equal(Object.keys(ENDINGS).length, 3);
  assert.equal(GAME.title, 'NÉMORA');
  assert.ok(GAME.jumpSpeed > 500 && GAME.gravity > 1000);
});

test('cada nivel tiene geometría, checkpoints, recuerdos y salida válidos', () => {
  for (const level of LEVELS) {
    assert.ok(!ids.has(level.id), `ID repetido: ${level.id}`);
    ids.add(level.id);
    assert.ok(level.width >= 6000);
    assert.ok(level.platforms.length >= 5);
    assert.ok(level.checkpoints.length >= 3);
    assert.equal(level.memories.length, 3);
    assert.ok(level.exit.x > 0 && level.exit.x < level.width);
    assert.ok(level.exit.y >= 0 && level.exit.y < 720);
    for (const p of level.platforms) {
      assert.ok(p.w > 0 && p.h > 0 && p.x >= 0 && p.x + p.w <= level.width + 1, `${level.id}: plataforma fuera de límites`);
      assert.ok(p.y > 100 && p.y <= 620);
    }
    for (const cp of level.checkpoints) {
      assert.ok(cp.x >= 0 && cp.x < level.width);
      assert.ok(cp.y > 300 && cp.y <= 620);
    }
  }
});

test('todos los recuerdos son únicos y tienen texto', () => {
  for (const level of LEVELS) for (const memory of level.memories) {
    assert.ok(!memoryIds.has(memory.id), `Recuerdo repetido: ${memory.id}`);
    memoryIds.add(memory.id);
    assert.ok(memory.title.length > 3);
    assert.ok(memory.text.length > 35);
  }
  assert.equal(memoryIds.size, 12);
});

test('interruptores, compuertas y secuencias están correctamente enlazados', () => {
  for (const level of LEVELS) {
    const switchIds = new Set(level.switches.map(s => s.id));
    for (const bridge of level.bridges || []) {
      if (bridge.switch) assert.ok(switchIds.has(bridge.switch), `${level.id}: falta ${bridge.switch}`);
      for (const required of bridge.requires || []) assert.ok(switchIds.has(required));
      if (bridge.sequence) assert.ok(level.sequences[bridge.sequence], `${level.id}: falta secuencia ${bridge.sequence}`);
    }
    for (const seq of Object.values(level.sequences || {})) {
      assert.ok(seq.order.length >= 2);
      for (const id of seq.order) assert.ok(switchIds.has(id), `${level.id}: nota desconocida ${id}`);
    }
    for (const s of level.switches) {
      if (s.sequence) {
        assert.ok(level.sequences[s.sequence]);
        assert.ok(level.sequences[s.sequence].order.includes(s.id));
      }
    }
  }
});

test('la primera compuerta no deja un vacío intransitable', () => {
  const city = LEVELS.find(l => l.id === 'city');
  const before = city.platforms.find(p => p.x === 1220 && !p.oneWay);
  assert.ok(before.x + before.w >= 2600);
  assert.ok(city.platforms.find(p => p.x === 2780 && !p.oneWay));
  assert.ok(2780 - (before.x + before.w) <= GAME.playerSpeed * 0.75);
});

test('los celadores tienen rangos de patrulla y detección válidos', () => {
  for (const level of LEVELS) for (const watcher of level.watchers || []) {
    assert.ok(watcher.minX <= watcher.maxX);
    assert.ok(watcher.x >= watcher.minX - 100 && watcher.x <= watcher.maxX + 100);
    assert.ok(watcher.y > 150 && watcher.y < 620);
  }
});

test('coberturas e interruptores no se superponen', () => {
  for (const level of LEVELS) {
    for (const c of level.covers || []) {
      for (const s of level.switches) {
        const xOverlap = s.x + 22 > c.x && s.x - 22 < c.x + c.w;
        const yOverlap = s.y > c.y && s.y - 94 < c.y + c.h;
        assert.ok(!(xOverlap && yOverlap), `${level.id}: cobertura solapa interruptor ${s.id}`);
      }
    }
  }
});
