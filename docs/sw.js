// Shell and index: network first, so updates arrive. Dictionary files: cache first.
const SHELL = 'absolam-shell', DATA = 'absolam-data';
const FILES = ['./', 'index.html', 'style.css', 'app.js', 'manifest.webmanifest', 'data/index.json', 'icons/icon-192.png',
  'fonts/im-fell-english-latin-400-normal.woff2', 'fonts/im-fell-english-latin-400-italic.woff2',
  'fonts/alegreya-latin-400-normal.woff2', 'fonts/alegreya-latin-400-italic.woff2', 'fonts/alegreya-latin-700-normal.woff2'];
self.addEventListener('install', e => e.waitUntil(caches.open(SHELL).then(c => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;
  const data = u.pathname.includes('/data/') && !u.pathname.endsWith('/index.json');
  const save = (name, r) => { if (r.ok) { const c = r.clone(); e.waitUntil(caches.open(name).then(x => x.put(e.request, c))); } return r; };
  e.respondWith(data
    ? caches.match(e.request).then(hit => hit || fetch(e.request).then(r => save(DATA, r)))
    : fetch(e.request).then(r => save(SHELL, r)).catch(() => caches.match(e.request, {ignoreSearch: true}).then(hit => hit || Response.error())));
});
