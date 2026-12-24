// Thông báo bật ra ngoài trang: xin quyền, đăng ký trình duyệt này với máy chủ, phát tiếng, và mở đúng chỗ khi
// người dùng bấm vào thông báo. service-worker.js là phần nhận thông báo.
(() => {
  const menu = document.getElementById("notification-menu");
  if (!menu) return; // đang dùng mật khẩu tạm
  const { pushKey, login } = menu.dataset;
  const isSupported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

  const send = async (path, fields = {}) => {
    const response = await fetch(path, {
      method: "POST",
      headers: { "X-CSRF-Token": document.querySelector('meta[name="csrf-token"]').content },
      body: new URLSearchParams(fields),
    });
    if (!response.ok || response.redirected) throw new Error(`Máy chủ trả về mã ${response.status}`);
  };

  const toBase64Url = (buffer) => (
    btoa(String.fromCharCode(...new Uint8Array(buffer))).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "")
  );
  const subscribe = (registration) => registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: pushKey,
  });

  // Máy chủ xóa đăng ký khi đăng xuất, nên lần đăng nhập sau phải đăng ký lại. Đã đăng ký rồi thì không gọi.
  async function tellServer(subscription) {
    const marker = `${login} ${subscription.endpoint}`;
    if (localStorage.getItem("push-registered") === marker) return;
    await send("/notifications/device", {
      endpoint: subscription.endpoint,
      public_key: toBase64Url(subscription.getKey("p256dh")),
      auth_secret: toBase64Url(subscription.getKey("auth")),
    });
    localStorage.setItem("push-registered", marker);
  }

  async function findState() {
    if (!isSupported) {
      const isAppleMobile = /iPhone|iPad/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
      return isAppleMobile ? "needs-install" : "unsupported";
    }
    if (Notification.permission === "denied") return "denied";
    const registration = await navigator.serviceWorker.getRegistration();
    let subscription = await registration?.pushManager.getSubscription();
    if (!subscription || Notification.permission !== "granted") return "off";
    if (toBase64Url(subscription.options.applicationServerKey) !== pushKey) { // máy chủ đã đổi khóa
      await subscription.unsubscribe();
      subscription = await subscribe(registration);
    }
    await tellServer(subscription);
    return "on";
  }
  async function showState() {
    let state = "off";
    try {
      state = await findState();
    } catch (error) {
      console.error("Không đăng ký lại được thông báo", error);
    }
    document.documentElement.dataset.push = state;
  }

  async function enable() {
    if (await Notification.requestPermission() !== "granted") {
      await showState();
      return showNotice("Chưa bật được vì trình duyệt chưa được cho phép hiện thông báo.", { isProblem: true });
    }
    await navigator.serviceWorker.register("/service-worker.js");
    await tellServer(await subscribe(await navigator.serviceWorker.ready));
    await showState();
    await send("/notifications/test");
    showNotice("Đã bật thông báo trên máy này.");
  }

  async function disable() {
    const registration = await navigator.serviceWorker.getRegistration();
    await (await registration?.pushManager.getSubscription())?.unsubscribe();
    localStorage.removeItem("push-registered");
    await send("/notifications/device/remove");
    await showState();
    showNotice("Đã tắt thông báo trên máy này.");
  }

  async function sendTest() {
    await send("/notifications/test");
    showNotice("Đã gửi. Thông báo sẽ hiện sau vài giây.");
  }

  const actions = [["[data-push-enable]", enable], ["[data-push-disable]", disable], ["[data-push-test]", sendTest]];
  document.addEventListener("click", async (event) => {
    const button = event.target.closest("button");
    const action = actions.find(([selector]) => button?.matches(selector))?.[1];
    if (!action) return;
    button.disabled = true;
    try {
      await action();
    } catch (error) {
      // Ví dụ Brave tắt sẵn dịch vụ nhận thông báo
      console.error("Không đổi được cài đặt thông báo", error);
      await showState();
      showNotice("Trình duyệt chưa kết nối được dịch vụ thông báo. Hãy thử lại sau.", { isProblem: true });
    } finally {
      button.disabled = false;
    }
  });
  document.addEventListener("htmx:afterRequest", (event) => {
    const form = event.detail.requestConfig.elt;
    if (event.detail.successful && form.matches(".notification-choices")) showNotice("Đã lưu cài đặt thông báo.");
  });

  showState();
  if (!isSupported) return;

  // ---------- Khi có thông báo ----------

  // Hai nốt ngắn. Trình duyệt không cho trang tự kêu khi người dùng chưa bấm gì trên trang; khi đó để hệ điều
  // hành kêu.
  function playChime() {
    if (!navigator.userActivation?.hasBeenActive) return false;
    const audio = new AudioContext();
    for (const [start, frequency] of [[0, 659], [0.14, 880]]) {
      const note = new OscillatorNode(audio, { frequency });
      const volume = new GainNode(audio, { gain: 0 });
      note.connect(volume).connect(audio.destination);
      const startsAt = audio.currentTime + start;
      volume.gain.linearRampToValueAtTime(0, startsAt);
      volume.gain.linearRampToValueAtTime(0.22, startsAt + 0.02);
      volume.gain.exponentialRampToValueAtTime(0.001, startsAt + 0.55);
      note.start(startsAt);
      note.stop(startsAt + 0.6);
    }
    setTimeout(() => audio.close(), 2000);
    return true;
  }

  // Người dùng đang nhìn đúng nơi thông báo dẫn tới: trang lớn, khung chat nhỏ hoặc cửa sổ chat
  function isShowing(path) {
    if (!document.hasFocus()) return false;
    const openChat = document.querySelector(`[data-window-address="${CSS.escape(path)}/partials/window"]`);
    return location.pathname === path || Boolean(openChat?.checkVisibility());
  }

  // Đọc ở đâu xong thì thông báo của mục đó cũng tự đóng. Việc không có trên chuông thì đóng khi mở trang của nó.
  async function closeReadNotifications() {
    const registration = await navigator.serviceWorker.getRegistration();
    for (const notification of await registration?.getNotifications() ?? []) {
      const { isOnBell, path } = notification.data;
      const isWaiting = isOnBell
        ? document.querySelector(`[data-notification="${CSS.escape(notification.tag)}"]`)
        : location.pathname !== path;
      if (!isWaiting) notification.close();
    }
  }
  document.addEventListener("notifications-updated", closeReadNotifications);
  closeReadNotifications();

  navigator.serviceWorker.addEventListener("message", (event) => {
    const { type, message, key, path } = event.data;
    if (type === "push-refresh") document.dispatchEvent(new Event("notifications-stale"));
    if (type === "push-received") {
      // Trang chi tiêu nhóm không tự cập nhật, nên đang mở nó vẫn cần báo
      const isShown = message.isOnBell && isShowing(message.path);
      event.ports[0].postMessage({ isShown, hasPlayed: !isShown && message.playsSound && playChime() });
    }
    if (type === "push-opened") {
      // Mục trên chuông biết mở khung chat nhỏ ngay tại trang, không làm mất nội dung đang viết dở
      const link = menu.querySelector(`[data-notification="${CSS.escape(key)}"]`);
      if (link) link.click();
      else if (location.pathname !== path) location.assign(path);
    }
  });
  navigator.serviceWorker.startMessages();
})();
