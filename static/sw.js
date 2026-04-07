// Minimal service worker for PWA installability — no caching, no fetch interception
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
