const CACHE = 'nemora-v1.0.0';
const ASSETS = [
  './', './index.html', './manifest.webmanifest', './styles/game.css',
  './js/bundle.js', './js/main.js', './js/game.js', './js/render.js', './js/data.js', './js/audio.js',
  './assets/runtime/iria-sheet.webp', './assets/runtime/iria-portrait.webp',
  './assets/runtime/watcher.webp', './assets/runtime/bg-city.webp',
  './assets/runtime/bg-cistern.webp', './assets/runtime/bg-choir.webp',
  './assets/runtime/bg-dawn.webp', './assets/runtime/icon-192.png',
  './assets/runtime/icon-512.png',
];
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(ASSETS)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key !== CACHE).map(key => caches.delete(key)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET') return;
  event.respondWith(caches.match(event.request).then(hit => hit || fetch(event.request).then(response => {
    const copy = response.clone();
    caches.open(CACHE).then(cache => cache.put(event.request, copy));
    return response;
  }).catch(() => caches.match('./index.html'))));
});
