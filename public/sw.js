// QR Studio offline cache. Bump the version with VERSION on each release
// so installed copies pick up the new page instead of serving a stale one.
var CACHE = 'qr-studio-v1.0.3';
var ASSETS = ['./', 'index.html', 'payloads.js', 'vendor/qrcode.js', 'icon.svg', 'manifest.webmanifest'];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (cache) { return cache.addAll(ASSETS); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) { return k !== CACHE; })
        .map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

// Cache-first: after the first load the whole studio works offline.
// The health endpoint is never cached (it must tell the truth).
self.addEventListener('fetch', function (event) {
  if (event.request.method !== 'GET') return;
  if (new URL(event.request.url).pathname.endsWith('/api/health')) return;
  event.respondWith(
    caches.match(event.request, { ignoreSearch: true }).then(function (hit) {
      return hit || fetch(event.request);
    })
  );
});
