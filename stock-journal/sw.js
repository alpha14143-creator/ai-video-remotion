// 背景程式（Service Worker）：收到推播時跳出通知，點通知打開台股助手
// 不做離線快取，網頁永遠顯示最新資料

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));

// 網頁和資料每次都向伺服器確認有沒有新版（GitHub Pages 預設會讓手機保留舊版 10 分鐘）
self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== self.location.origin) return;
  // 用網址重新發出（換頁的請求不能直接加設定）；失敗就照原本方式抓
  e.respondWith(fetch(req.url, { cache: 'no-cache' }).catch(() => fetch(req)));
});

self.addEventListener('push', (e) => {
  let m = {};
  try { m = e.data ? e.data.json() : {}; } catch { m = { body: e.data ? e.data.text() : '' }; }
  e.waitUntil(self.registration.showNotification(m.title || '台股助手', {
    body: m.body || '',
    icon: 'icon-192.png',
    badge: 'icon-192.png',
    data: { url: m.url || './' },
    tag: m.tag || undefined,
  }));
});

self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || './';
  e.waitUntil((async () => {
    const wins = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    for (const w of wins) if ('focus' in w) { w.navigate && w.navigate(url).catch(() => {}); return w.focus(); }
    return self.clients.openWindow(url);
  })());
});
