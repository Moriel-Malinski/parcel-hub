// Keeps the app shell available offline. Package data (/api) is never cached.
const CACHE = "parcelhub-v9";
const SHELL = ["/", "/style.css", "/app.js", "/i18n.js", "/locales/en.json", "/icon.svg", "/manifest.webmanifest"];

self.addEventListener("install", (e) => {
  // "reload": take fresh copies from the server, never a copy the browser kept from an older version.
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL.map((u) => new Request(u, { cache: "reload" })))).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  // Network first, so updates show up right away; the saved copy is only for when the server can't be reached.
  // "no-cache": always ask the server whether the file changed (the browser may not guess).
  const req = e.request.mode === "navigate" ? e.request : new Request(e.request, { cache: "no-cache" });
  e.respondWith(
    fetch(req)
      .then((res) => {
        if (res.ok) {
          const copy = res.clone();
          // One saved copy per file, whatever "?v=..." its address carries.
          caches.open(CACHE).then((c) => c.delete(e.request, { ignoreSearch: true }).then(() => c.put(e.request, copy))).catch(() => {});
        }
        return res;
      })
      .catch(() => caches.match(e.request, { ignoreSearch: true }).then((r) => r || caches.match("/")))
  );
});
