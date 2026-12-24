const CACHE_NAME = "bchat1493-shell-v1";
const APP_SHELL = ["/", "/static/css/style.css", "/static/js/main.js", "/static/images/logo.png", "/static/manifest.json"];
self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL)).catch(() => {}));
  self.skipWaiting();
});
self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  event.respondWith(
    caches.match(event.request).then((cached) => {
      const network = fetch(event.request).then((resp) => {
        if (resp.ok) { const clone = resp.clone(); caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone)); }
        return resp;
      }).catch(() => cached);
      return cached || network;
    })
  );
});
self.addEventListener("sync", (event) => { if (event.tag === "bchat1493-flush-outbox") event.waitUntil(flushOutbox()); });

self.addEventListener("push", (event) => {
  let data = { title: "B-Chat1493", body: "You have a new notification.", url: "/" };
  try { data = event.data.json(); } catch (e) {}
  event.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
      icon: "/static/images/logo.png",
      badge: "/static/images/logo.png",
      data: { url: data.url || "/" },
    })
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/";
  event.waitUntil(clients.openWindow(url));
});
async function flushOutbox() {
  const db = await openOutboxDB();
  const items = await new Promise((resolve) => {
    const req = db.transaction("outbox", "readonly").objectStore("outbox").getAll();
    req.onsuccess = () => resolve(req.result || []); req.onerror = () => resolve([]);
  });
  for (const item of items) {
    try {
      const resp = await fetch(item.url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(item.body) });
      if (resp.ok) db.transaction("outbox", "readwrite").objectStore("outbox").delete(item.id);
    } catch (e) {}
  }
}
function openOutboxDB() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open("bchat1493-offline", 1);
    req.onupgradeneeded = () => { const db = req.result; if (!db.objectStoreNames.contains("outbox")) db.createObjectStore("outbox", { keyPath: "id", autoIncrement: true }); };
    req.onsuccess = () => resolve(req.result); req.onerror = () => reject(req.error);
  });
}
