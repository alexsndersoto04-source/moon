import { Game, defaultSave } from './game.js';
import { installRenderer } from './render.js';
import { LEVELS, ENDINGS } from './data.js';

installRenderer(Game);
const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const formatTime = seconds => `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;
let game;
let settingsOrigin = 'title';
let chapterOrigin = 'title';
let toastTimer;
let deathTimer;

const screens = ['#title', '#pause-screen', '#chapter-screen', '#settings-screen', '#chapter-complete', '#choice-screen', '#ending-screen'];
function hideScreens() {
  screens.forEach(id => $(id).classList.add('hidden'));
}
function clearTouchUI() {
  game?.resetInputs();
  $$('[data-control]').forEach(button => {
    button.classList.remove('pressed');
    delete button.dataset.pointer;
  });
}
function setPlayChrome(visible) {
  $('#hud').classList.toggle('hidden', !visible);
  $('#touch').classList.toggle('hidden', !visible);
  document.body.classList.toggle('in-game', visible);
  document.body.classList.toggle('cinematic', visible);
  if (!visible) {
    clearTouchUI();
    $('#context').classList.add('hidden');
    $('#touch-action').classList.add('context-hidden');
    $('#subtitle').classList.add('hidden');
    $('#toast').classList.add('hidden');
    $('#death').classList.add('hidden');
    if (game) { game.dialog = null; game.toast = null; }
  }
}

const ui = {
  enterGame() {
    clearTouchUI();
    hideScreens();
    setPlayChrome(true);
    $('#death').classList.add('hidden');
    this.clearSubtitle();
    this.clearToast();
  },
  showTitle() {
    hideScreens();
    setPlayChrome(false);
    $('#title').classList.remove('hidden');
    $('#continue').classList.toggle('hidden', !(game.save.completed.length || game.save.lastLevel || Object.keys(game.save.checkpoints).length));
    game.state = 'title';
    game.level = null;
    game.audio.setMood('city');
  },
  pause() {
    if (!game || game.state !== 'playing') return;
    game.state = 'paused';
    clearTouchUI();
    $('#pause-screen').classList.remove('hidden');
    $('#touch').classList.add('hidden');
  },
  resume() {
    if (!game || game.state !== 'paused') return;
    clearTouchUI();
    game.audio.unlock();
    game.state = 'playing';
    game.accumulator = 0;
    $('#pause-screen').classList.add('hidden');
    $('#touch').classList.remove('hidden');
    game.lastFrame = performance.now();
  },
  updateHUD(data) {
    $('#hud-chapter').textContent = data.chapter.toUpperCase();
    $('#hud-place').textContent = data.place.toUpperCase();
    $('#hud-objective').textContent = data.objective;
    $('#hud-memories').textContent = `◇ ${data.memories}/${data.totalMemories}`;
    $('#resonance-meter').style.setProperty('--charge', data.resonance.toFixed(3));
    $('#alert-meter').classList.toggle('visible', data.alert > 0.04);
    $('#alert-meter i').style.width = `${Math.min(100, data.alert * 100)}%`;
    $('#hidden-indicator').classList.toggle('hidden', !data.hidden);
    $('#chase-meter').classList.toggle('hidden', data.chase === null);
    if (data.chase !== null) $('#chase-meter b').textContent = `${data.chase} m`;
    const context = data.context;
    $('#context').classList.toggle('hidden', !context);
    $('#touch-action').classList.toggle('context-hidden', !context);
    if (context) {
      $('#context-key').textContent = 'E';
      $('#context-label').textContent = context.label;
      $('#context-detail').textContent = context.detail;
      $('#touch-action').textContent = context.label;
    }
  },
  showSubtitle(speaker, text) {
    $('#speaker').textContent = speaker;
    $('#subtitle-text').textContent = text;
    const el = $('#subtitle');
    el.classList.remove('hidden');
    el.style.animation = 'none';
    requestAnimationFrame(() => { el.style.animation = ''; });
  },
  clearSubtitle() { $('#subtitle').classList.add('hidden'); },
  showToast(text) {
    clearTimeout(toastTimer);
    $('#toast').textContent = text;
    $('#toast').classList.remove('hidden');
  },
  clearToast() { $('#toast').classList.add('hidden'); },
  death(reason) {
    clearTimeout(deathTimer);
    $('#death-reason').textContent = reason;
    $('#death').classList.remove('hidden');
    deathTimer = setTimeout(() => $('#death').classList.add('hidden'), 1400);
  },
  showChapterComplete(data) {
    hideScreens();
    setPlayChrome(false);
    $('#chapter-complete').classList.remove('hidden');
    $('#complete-title').textContent = `${data.level.number} · ${data.level.name}`;
    $('#complete-place').textContent = data.level.place;
    $('#stat-time').textContent = formatTime(data.time);
    $('#stat-deaths').textContent = data.deaths;
    $('#stat-memories').textContent = `${data.memories}/${data.totalMemories}`;
    $('#next-chapter').dataset.next = data.next;
    $('#next-chapter').textContent = data.final ? 'Ver el final →' : 'Continuar la señal →';
  },
  showCoreChoice({ allMemories, onChoose }) {
    hideScreens();
    setPlayChrome(false);
    $('#choice-screen').classList.remove('hidden');
    const descriptions = {
      free: ['PUERTA ABIERTA', 'Rompe la partitura. La ciudad despertará a un mañana incierto, pero suyo.'],
      control: ['LA NUEVA DIRECTORA', 'Toma el núcleo. Conservarás la paz, pero toda decisión pasará por tus manos.'],
      listen: ['TODAS LAS VOCES', 'Entrega los doce recuerdos al Coro y permite que la Máquina responda por sí misma.'],
    };
    const ids = allMemories ? ['free', 'control', 'listen'] : ['free', 'control'];
    $('#choice-list').innerHTML = '';
    for (const id of ids) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = `choice-card${id === 'listen' ? ' true-ending' : ''}`;
      button.innerHTML = `<span>${descriptions[id][0]}</span><h3>${ENDINGS[id].title}</h3><p>${descriptions[id][1]}</p>`;
      button.addEventListener('click', async () => { await game.audio.unlock(); game.audio.play('ui'); onChoose(id); });
      $('#choice-list').appendChild(button);
    }
  },
  showEnding(ending) {
    hideScreens();
    setPlayChrome(false);
    $('#ending-screen').classList.remove('hidden');
    $('#ending-kicker').textContent = ending.kicker;
    $('#ending-title').textContent = ending.title;
    $('#ending-text').textContent = ending.text;
  },
  refreshChapters() {
    const list = $('#chapter-list');
    list.innerHTML = '';
    LEVELS.forEach((level, index) => {
      const unlocked = index < game.save.unlocked;
      const button = document.createElement('button');
      button.type = 'button';
      button.disabled = !unlocked;
      button.className = `chapter-card${unlocked ? '' : ' locked'}${game.save.completed.includes(level.id) ? ' completed' : ''}`;
      button.style.backgroundImage = `linear-gradient(180deg, rgba(9,18,22,.20), rgba(5,11,14,.92)), url('assets/runtime/bg-${level.background}.webp')`;
      button.style.backgroundSize = 'cover';
      button.style.backgroundPosition = 'center';
      button.innerHTML = `<span class="number">${unlocked ? level.number : '×'}</span><h3>${unlocked ? level.name : 'Señal bloqueada'}</h3><p>${unlocked ? level.place : 'Completa el capítulo anterior'}</p>`;
      if (unlocked) button.addEventListener('click', async () => { await game.audio.unlock(); game.startLevel(index, true); });
      list.appendChild(button);
    });
    const totalMemories = LEVELS.reduce((sum, level) => sum + level.memories.length, 0);
    $('#archive-memories').textContent = `${game.save.memories.length} / ${totalMemories} recuerdos`;
    $('#archive-endings').textContent = `${game.save.endings.length} / 3 finales`;
  },
};

function showChapters(origin = 'title') {
  chapterOrigin = origin;
  hideScreens();
  ui.refreshChapters();
  $('#chapter-screen').classList.remove('hidden');
}
function closeChapters() {
  $('#chapter-screen').classList.add('hidden');
  if (chapterOrigin === 'ending') $('#ending-screen').classList.remove('hidden');
  else if (chapterOrigin === 'complete') $('#chapter-complete').classList.remove('hidden');
  else $('#title').classList.remove('hidden');
}
function openSettings(origin) {
  settingsOrigin = origin;
  syncSettings();
  $('#settings-screen').classList.remove('hidden');
}
function closeSettings() {
  $('#settings-screen').classList.add('hidden');
  if (settingsOrigin === 'pause') $('#pause-screen').classList.remove('hidden');
}
function syncSettings() {
  const s = game.save.settings;
  $('#setting-sound').checked = s.sound;
  $('#setting-haptics').checked = s.haptics;
  $('#setting-shake').checked = s.reducedShake;
  $('#setting-left').checked = s.leftHanded;
  $('#setting-opacity').value = s.touchOpacity;
}
function applySettings() {
  const s = game.save.settings;
  document.body.classList.toggle('left-handed', s.leftHanded);
  document.documentElement.style.setProperty('--touch-opacity', s.touchOpacity);
  game.audio.applySettings();
  game.persist();
}
async function enterFullscreen() {
  if (!matchMedia('(pointer: coarse)').matches) return;
  try { await document.documentElement.requestFullscreen?.(); } catch {}
  try { await screen.orientation?.lock?.('landscape'); } catch {}
}
async function newGame() {
  const hasProgress = game.save.completed.length || game.save.memories.length || Object.keys(game.save.checkpoints).length;
  if (hasProgress && !confirm('¿Comenzar una nueva partida? Se conservarán los ajustes, pero el progreso y los recuerdos volverán al inicio.')) return;
  const settings = { ...game.save.settings };
  game.save = defaultSave();
  game.save.settings = settings;
  game.persist();
  await enterFullscreen();
  game.startLevel(0, false);
}

function bindUI() {
  $('#continue').addEventListener('click', async () => { await enterFullscreen(); game.startLevel(game.save.lastLevel || 0, true); });
  $('#new-game').addEventListener('click', newGame);
  $('#chapters').addEventListener('click', () => showChapters('title'));
  $('#settings').addEventListener('click', () => openSettings('title'));
  $('#pause').addEventListener('click', () => ui.pause());
  $('#resume').addEventListener('click', () => ui.resume());
  $('#restart').addEventListener('click', () => game.restartCheckpoint());
  $('#pause-settings').addEventListener('click', () => openSettings('pause'));
  $('#quit-title').addEventListener('click', () => ui.showTitle());
  $('[data-close="chapters"]').addEventListener('click', closeChapters);
  $('[data-close="settings"]').addEventListener('click', closeSettings);
  $('#next-chapter').addEventListener('click', event => game.startLevel(Number(event.currentTarget.dataset.next), true));
  $('#complete-title-button').addEventListener('click', () => ui.showTitle());
  $('#ending-chapters').addEventListener('click', () => { ui.showTitle(); showChapters('title'); });
  $('#ending-title-button').addEventListener('click', () => ui.showTitle());
  $('#setting-sound').addEventListener('change', event => { game.save.settings.sound = event.target.checked; game.audio.unlock(); applySettings(); });
  $('#setting-haptics').addEventListener('change', event => { game.save.settings.haptics = event.target.checked; applySettings(); });
  $('#setting-shake').addEventListener('change', event => { game.save.settings.reducedShake = event.target.checked; applySettings(); });
  $('#setting-left').addEventListener('change', event => { game.save.settings.leftHanded = event.target.checked; applySettings(); });
  $('#setting-opacity').addEventListener('input', event => { game.save.settings.touchOpacity = Number(event.target.value); applySettings(); });
  document.addEventListener('pointerdown', () => {
    if (game?.audio && (!game.audio.ctx || game.audio.ctx.state === 'suspended')) game.audio.unlock();
  });
  document.addEventListener('contextmenu', event => event.preventDefault());
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && game?.state === 'playing') ui.pause();
  });
  window.addEventListener('resize', () => game?.resize());
  window.addEventListener('orientationchange', () => setTimeout(() => game?.resize(), 250));
}

function handleBack() {
  if (!$('#settings-screen').classList.contains('hidden')) { closeSettings(); return true; }
  if (!$('#chapter-screen').classList.contains('hidden')) { closeChapters(); return true; }
  if (game?.state === 'playing') { ui.pause(); return true; }
  if (game?.state === 'paused') { ui.resume(); return true; }
  return false;
}
window.__nemoraHandleBack = handleBack;

const keyMap = {
  ArrowLeft: 'left', KeyA: 'left', ArrowRight: 'right', KeyD: 'right', ArrowDown: 'down', KeyS: 'down', KeyC: 'down',
  Space: 'jump', ArrowUp: 'jump', KeyW: 'jump', KeyE: 'interact', Enter: 'interact', KeyQ: 'pulse', KeyK: 'pulse',
};
document.addEventListener('keydown', event => {
  if (event.code === 'Escape') {
    handleBack();
    return;
  }
  const control = keyMap[event.code];
  if (!control || !game) return;
  if (game.state === 'playing') event.preventDefault();
  game.setInput(control, true);
});
document.addEventListener('keyup', event => {
  const control = keyMap[event.code];
  if (!control || !game) return;
  if (game.state === 'playing') event.preventDefault();
  game.setInput(control, false);
});
window.addEventListener('blur', () => {
  clearTouchUI();
});

function bindTouch() {
  $$('[data-control]').forEach(button => {
    const control = button.dataset.control;
    const release = event => {
      if (event.pointerId !== undefined && button.dataset.pointer !== String(event.pointerId)) return;
      game?.setInput(control, false);
      button.classList.remove('pressed');
      delete button.dataset.pointer;
    };
    button.addEventListener('pointerdown', event => {
      event.preventDefault();
      button.dataset.pointer = String(event.pointerId);
      game?.setInput(control, true);
      button.classList.add('pressed');
      if (game?.save.settings.haptics) navigator.vibrate?.(7);
      try { button.setPointerCapture?.(event.pointerId); } catch {}
    });
    button.addEventListener('pointerup', release);
    button.addEventListener('pointercancel', release);
    button.addEventListener('lostpointercapture', release);
  });
}

async function loadAssets(onProgress) {
  const names = ['city', 'cistern', 'choir', 'dawn'];
  const total = names.length + 2;
  let done = 0;
  const tick = () => onProgress(++done / total);
  const load = src => new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => { tick(); resolve(image); };
    image.onerror = () => reject(new Error(`No se pudo cargar ${src}`));
    image.src = src;
  });
  const backgrounds = {};
  await Promise.all(names.map(async name => { backgrounds[name] = await load(`assets/runtime/bg-${name}.webp`); }));
  const [sheet, watcher] = await Promise.all([
    load('assets/runtime/iria-sheet.webp'), load('assets/runtime/watcher.webp'),
  ]);
  const frames = Array.from({ length: 16 }, (_, index) => ({ x: (index % 4) * 256, y: Math.floor(index / 4) * 256, w: 256, h: 256 }));
  return { backgrounds, sheet, watcher, frames };
}

(async function boot() {
  bindUI();
  bindTouch();
  try {
    const assets = await loadAssets(progress => { $('#load-bar').style.width = `${Math.max(5, progress * 100)}%`; });
    game = new Game($('#game'), ui, assets);
    window.nemora = game;
    applySettings();
    game.start();
    $('#loading').classList.add('hidden');
    ui.showTitle();
    if ('serviceWorker' in navigator && location.protocol.startsWith('http')) {
      navigator.serviceWorker.register('sw.js').catch(() => {});
    }
  } catch (error) {
    console.error(error);
    $('#loading p').textContent = 'NO SE PUDO CARGAR LA SEÑAL';
    $('#loading .loading-mark').textContent = '×';
  }
})();
