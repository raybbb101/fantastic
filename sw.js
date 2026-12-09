// Service worker: the app shell is cached on install, the large assets
// (3D models, panorama, hand-tracking model) are cached the first time they are used.
const VERSION = 'tanpopo-v3';
const SHELL = [
  './', 'index.html', 'css/style.css', 'manifest.webmanifest',
  'js/app.js', 'js/hand.js', 'js/voice.js', 'js/breath.js', 'js/orientation.js', 'js/fx.js', 'js/plant.js', 'js/meadow.js', 'js/sunflower.js',
  'vendor/three/three.module.js', 'vendor/three/three.core.js',
  'vendor/three/addons/loaders/GLTFLoader.js', 'vendor/three/addons/utils/BufferGeometryUtils.js',
  'vendor/three/addons/utils/SkeletonUtils.js', 'vendor/three/addons/environments/RoomEnvironment.js',
  'icons/icon-192.png', 'icons/icon-512.png', 'assets/field_small.jpg',
];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return;
  const big = /\/(assets|models|vendor\/mediapipe)\//.test(req.url);
  if (big) {
    // cache-first for heavy, versioned assets
    e.respondWith(caches.open(VERSION).then(async (c) => {
      const hit = await c.match(req);
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok) c.put(req, res.clone());
      return res;
    }));
  } else {
    // network-first for the app code so updates arrive quickly, cache as fallback
    e.respondWith(fetch(req).then((res) => {
      if (res.ok) {
        const copy = res.clone();
        caches.open(VERSION).then((c) => c.put(req, copy));
      }
      return res;
    }).catch(() => caches.match(req).then((r) => r || caches.match('index.html'))));
  }
});
