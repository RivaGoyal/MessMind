/* MessMind customer app - service worker.
   Pages are always loaded from the network (they show live orders and
   payments). Only the app's own static files are cached, plus an offline
   page shown when there is no connection. */
const CACHE = "messmind-app-v1";
const ASSETS = [
    "/static/portal/offline.html",
    "/static/portal/app.css",
    "/static/portal/app.js",
    "/static/vendor/bootstrap.min.css",
    "/static/portal/icon-192.png"
];

self.addEventListener("install", (event) => {
    event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(ASSETS)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
    event.waitUntil(
        caches.keys()
            .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
            .then(() => self.clients.claim())
    );
});

self.addEventListener("fetch", (event) => {
    const request = event.request;
    if (request.method !== "GET") {
        return;
    }
    const url = new URL(request.url);
    if (url.origin !== self.location.origin) {
        return;
    }
    if (request.mode === "navigate") {
        event.respondWith(fetch(request).catch(() => caches.match("/static/portal/offline.html")));
        return;
    }
    if (url.pathname.startsWith("/static/")) {
        // Network first (always the newest version), cache only as offline fallback
        event.respondWith(
            fetch(request).then((response) => {
                if (response.ok) {
                    const copy = response.clone();
                    caches.open(CACHE).then((cache) => cache.put(request, copy));
                }
                return response;
            }).catch(() => caches.match(request))
        );
    }
});
