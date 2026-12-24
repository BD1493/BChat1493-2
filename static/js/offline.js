window.BChatOffline = (function () {
  "use strict";
  function openDB() {
    return new Promise((resolve, reject) => {
      const req = indexedDB.open("bchat1493-offline", 1);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains("outbox")) db.createObjectStore("outbox", { keyPath: "id", autoIncrement: true });
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  }
  async function queueMessage(url, body) {
    const db = await openDB();
    db.transaction("outbox", "readwrite").objectStore("outbox").add({ url, body, queued_at: Date.now() });
    requestSync();
  }
  async function requestSync() {
    if ("serviceWorker" in navigator && "SyncManager" in window) {
      try { const reg = await navigator.serviceWorker.ready; await reg.sync.register("bchat1493-flush-outbox"); return; } catch (e) {}
    }
    manualFlush();
  }
  async function manualFlush() {
    if (!navigator.onLine) return;
    const db = await openDB();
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
  function registerServiceWorker() {
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("/service-worker.js").catch(() => {});
  }
  window.addEventListener("online", manualFlush);
  return { queueMessage, registerServiceWorker, manualFlush };
})();
document.addEventListener("DOMContentLoaded", () => window.BChatOffline.registerServiceWorker());
