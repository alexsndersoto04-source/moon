import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const src = join(root, 'src');

test('la shell HTML contiene canvas, menús, HUD y controles táctiles', () => {
  const html = readFileSync(join(src, 'index.html'), 'utf8');
  for (const id of ['game', 'title', 'hud', 'touch', 'pause-screen', 'chapter-screen', 'settings-screen', 'choice-screen', 'ending-screen']) {
    assert.ok(html.includes(`id="${id}"`), `Falta #${id}`);
  }
  for (const control of ['left', 'right', 'down', 'jump', 'pulse', 'interact']) {
    assert.ok(html.includes(`data-control="${control}"`), `Falta control ${control}`);
  }
  assert.ok(html.includes('lang="es"'));
  assert.ok(html.includes('manifest.webmanifest'));
});

test('el manifiesto es instalable, horizontal y offline', () => {
  const manifest = JSON.parse(readFileSync(join(src, 'manifest.webmanifest'), 'utf8'));
  assert.equal(manifest.display, 'fullscreen');
  assert.equal(manifest.orientation, 'landscape');
  assert.ok(manifest.icons.some(icon => icon.sizes === '512x512'));
  for (const icon of manifest.icons) assert.ok(existsSync(join(src, icon.src)), `Falta ${icon.src}`);
});

test('todos los assets locales referenciados existen', () => {
  const required = [
    'assets/runtime/iria-sheet.webp', 'assets/runtime/iria-portrait.webp', 'assets/runtime/watcher.webp',
    'assets/runtime/bg-city.webp', 'assets/runtime/bg-cistern.webp', 'assets/runtime/bg-choir.webp',
    'assets/runtime/bg-dawn.webp', 'js/main.js', 'js/game.js', 'js/render.js', 'js/audio.js',
    'js/data.js', 'styles/game.css', 'sw.js',
  ];
  for (const file of required) assert.ok(existsSync(join(src, file)), `Falta ${file}`);
});

test('el proyecto Android es una app nativa independiente y sin permisos invasivos', () => {
  const manifest = readFileSync(join(root, 'android/app/src/main/AndroidManifest.xml'), 'utf8');
  assert.ok(manifest.includes('android.intent.category.LAUNCHER'));
  assert.ok(manifest.includes('android:screenOrientation="sensorLandscape"'));
  assert.ok(!manifest.includes('android.permission.INTERNET'));
  assert.ok(!manifest.includes('android.permission.ACCESS_FINE_LOCATION'));
  assert.ok(existsSync(join(root, 'android/app/src/main/java/com/nemora/game/MainActivity.java')));
});

test('el build de producción usa un bundle compatible con WebView file://', () => {
  const build = readFileSync(join(root, 'tools/build-web.js'), 'utf8');
  assert.ok(build.includes("format: 'iife'"));
  assert.ok(build.includes('js/bundle.js'));
  assert.ok(build.includes('android/app/src/main/assets'));
});
