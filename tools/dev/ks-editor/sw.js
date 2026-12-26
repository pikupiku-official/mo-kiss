const CACHE_NAME = "mo-kiss-ks-editor-v3";
const APP_SHELL = [
  "./",
  "./index.html",
  "./preview_engine.js?v=20261226-mokiss",
  "./MokissGothic.woff",
  "./MokissGothic-OFL.txt",
  "./offline_store.js",
  "./manifest.webmanifest"
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
    ))
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  const isAppAsset = url.origin === self.location.origin;
  const isGithubRead = url.hostname === "api.github.com" || url.hostname === "raw.githubusercontent.com";
  if (!isAppAsset && !isGithubRead) return;

  event.respondWith((async () => {
    const cache = await caches.open(CACHE_NAME);
    try {
      // App shell updates must not be hidden by the browser's HTTP cache.
      const networkRequest = isAppAsset ? new Request(request, { cache: "no-store" }) : request;
      const response = await fetch(networkRequest);
      if (response.ok || response.type === "opaque") {
        cache.put(request, response.clone()).catch(() => {});
      }
      return response;
    } catch (error) {
      const cached = await cache.match(request);
      if (cached) return cached;
      throw error;
    }
  })());
});
