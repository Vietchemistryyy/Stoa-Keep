// Chạy nền trong trình duyệt để nhận thông báo từ máy chủ, kể cả khi không còn trang nào mở. Không lưu trang
// hay dữ liệu nào để dùng khi mất mạng. Phần nằm trong trang là push-notifications.js.

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

const listWindows = () => self.clients.matchAll({ type: "window", includeUncontrolled: true });
const pickWindow = (windows) => (
  windows.find((page) => page.focused) ?? windows.find((page) => page.visibilityState === "visible") ?? windows[0]
);

// Trang trả lời { isShown, hasPlayed }. Trang bị trình duyệt cho ngủ không trả lời thì thôi chờ.
function ask(page, message) {
  return new Promise((resolve) => {
    const channel = new MessageChannel();
    channel.port1.onmessage = (event) => resolve(event.data);
    setTimeout(() => resolve({}), 1500);
    page.postMessage({ type: "push-received", message }, [channel.port2]);
  });
}

async function deliver(message) {
  const windows = await listWindows();
  for (const page of windows) page.postMessage({ type: "push-refresh" });
  // Chỉ một trang được hỏi, nên mở nhiều cửa sổ cũng chỉ kêu một lần
  const page = pickWindow(windows);
  const { isShown, hasPlayed } = page ? await ask(page, message) : {};
  if (isShown) return; // đang nhìn đúng cuộc trò chuyện đó, hoặc trang đã tự báo
  await self.registration.showNotification(message.title, {
    body: message.body,
    icon: "/static/app-icon-192.png",
    tag: message.key,
    renotify: true,
    silent: !message.playsSound || Boolean(hasPlayed),
    data: { key: message.key, path: message.path, isOnBell: message.isOnBell },
  });
}

self.addEventListener("push", (event) => event.waitUntil(deliver(event.data.json())));

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const { key, path } = event.notification.data;
  event.waitUntil((async () => {
    const page = pickWindow(await listWindows());
    if (!page) return self.clients.openWindow(path);
    page.postMessage({ type: "push-opened", key, path });
    return page.focus();
  })());
});
