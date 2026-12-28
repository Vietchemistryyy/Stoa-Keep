// Thông báo bật ra ngoài trang: xin quyền, đăng ký trình duyệt này với máy chủ, phát tiếng, và mở đúng chỗ khi
// người dùng bấm vào thông báo. service-worker.js là phần nhận thông báo.
(() => {
  const menu = document.getElementById("notification-menu");
  if (!menu) return; // đang dùng mật khẩu tạm
  const { pushKey, login } = menu.dataset;
  const root = document.documentElement;
  const isSupported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

  const send = async (path, fields = {}) => {
    const response = await fetch(path, {
      method: "POST",
      headers: { "X-CSRF-Token": document.querySelector('meta[name="csrf-token"]').content },
      body: new URLSearchParams(fields),
    });
    if (!response.ok || response.redirected) {
      throw Object.assign(new Error(`Máy chủ trả về mã ${response.status}`), { status: response.redirected ? 403 : response.status });
    }
    return response.text();
  };

  const toBase64Url = (buffer) => (
    btoa(String.fromCharCode(...new Uint8Array(buffer))).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "")
  );
  const subscribe = (registration) => registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: pushKey,
  });

  // Máy chủ xóa đăng ký khi đăng xuất, nên lần đăng nhập sau phải đăng ký lại. Mỗi ngày cũng báo lại một lần,
  // phòng khi máy chủ không còn giữ đăng ký này.
  async function tellServer(subscription) {
    const marker = `${login} ${subscription.endpoint} ${new Date().toDateString()}`;
    if (localStorage.getItem("push-registered") === marker) return;
    await send("/notifications/device", {
      endpoint: subscription.endpoint,
      public_key: toBase64Url(subscription.getKey("p256dh")),
      auth_secret: toBase64Url(subscription.getKey("auth")),
    });
    localStorage.setItem("push-registered", marker);
  }

  async function register() {
    await navigator.serviceWorker.register("/service-worker.js");
    const registration = await navigator.serviceWorker.ready;
    let subscription;
    try {
      subscription = await subscribe(registration);
    } catch (error) {
      if (error.name === "NotAllowedError") throw error;
      // Đăng ký cũ bị hỏng hoặc dùng khóa khác cũng gây lỗi này: bỏ hết rồi làm lại một lần
      console.warn("Đăng ký nhận thông báo lần đầu không được, thử lại từ đầu", error);
      await (await registration.pushManager.getSubscription())?.unsubscribe();
      await registration.unregister();
      await navigator.serviceWorker.register("/service-worker.js");
      subscription = await subscribe(await navigator.serviceWorker.ready);
    }
    await tellServer(subscription);
  }

  // Nói đúng việc cần làm theo từng trình duyệt. Tên lỗi ở cuối để người dùng gửi lại khi cần giúp.
  function explainFailure(error) {
    if (error.status === 400) return "Stoa Keep chưa gửi được thông báo tới trình duyệt này. Hãy dùng Chrome, Edge, Firefox hoặc Safari.";
    if (error.status) return explainProblem(error.status);
    if (error instanceof TypeError) return explainProblem(0);
    if (navigator.brave) return 'Brave đang tắt dịch vụ thông báo. Mở brave://settings/privacy, bật "Use Google services for push messaging", mở lại Brave rồi bật lại ở đây.';
    if (/OPR\//.test(navigator.userAgent)) return "Opera đang có lỗi nên chưa đăng ký được thông báo của trang web. Hãy dùng Chrome, Edge hoặc Firefox.";
    return `Trình duyệt chưa đăng ký được với dịch vụ thông báo của hãng, thường do mạng công ty, VPN hoặc phần mềm chặn. Hãy thử mạng khác như 4G, hoặc dùng Chrome, Edge, Firefox bản mới. (Mã lỗi: ${error.name})`;
  }

  async function findState() {
    if (/Zalo|FBAN|FBAV|FB_IAB|Instagram|; wv\)/.test(navigator.userAgent)) return "in-app";
    if (!isSupported) {
      const isAppleMobile = /iPhone|iPad/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
      return isAppleMobile ? "needs-install" : "unsupported";
    }
    if (Notification.permission === "denied") return "denied";
    if (Notification.permission !== "granted") return "off";
    const registration = await navigator.serviceWorker.getRegistration();
    let subscription = await registration?.pushManager.getSubscription();
    if (!subscription) {
      // Vẫn còn quyền mà mất đăng ký thì là trình duyệt tự bỏ, không phải người dùng tắt
      if (!localStorage.getItem("push-registered")) return "off";
      await register();
      return "on";
    }
    const usedKey = subscription.options?.applicationServerKey;
    if (usedKey && toBase64Url(usedKey) !== pushKey) { // máy chủ đã đổi khóa
      await subscription.unsubscribe();
      subscription = await subscribe(registration);
    }
    await tellServer(subscription);
    return "on";
  }

  // Ba thuộc tính trên thẻ <html> để CSS chọn phần cần hiện: trạng thái, đã từng bật mà nay mất, có nên mời bật
  async function showState() {
    let state = "off";
    try {
      state = await findState();
    } catch (error) {
      console.error("Không đăng ký lại được thông báo", error);
    }
    root.dataset.push = state;
    const isLost = state === "off" && localStorage.getItem("push-registered") !== null;
    const isDue = isLost || Date.now() >= Number(localStorage.getItem("push-invitation-after"));
    root.toggleAttribute("data-push-lost", isLost);
    root.toggleAttribute("data-push-invited", isDue && !["on", "unsupported"].includes(state));
  }
  const inviteAgainAfter = (days) => localStorage.setItem("push-invitation-after", Date.now() + days * 86400000);

  // Thông báo thử đi hết đường thật: máy chủ, dịch vụ của trình duyệt, rồi service worker báo lại cho trang.
  // Gọi trước khi gửi. Trả false khi 15 giây sau vẫn chưa tới.
  const waitForTest = () => new Promise((resolve) => {
    const timer = setTimeout(() => finish(false), 15000);
    const listen = ({ data }) => { if (data.type === "push-refresh" && data.key === "test") finish(true); };
    const finish = (hasArrived) => {
      clearTimeout(timer);
      navigator.serviceWorker.removeEventListener("message", listen);
      resolve(hasArrived);
    };
    navigator.serviceWorker.addEventListener("message", listen);
  });

  async function sendTest() {
    const result = await send("/notifications/test");
    if (!["unregistered", "gone"].includes(result)) return result;
    // Máy chủ không còn giữ đăng ký của máy này: bỏ đăng ký cũ, làm lại từ đầu rồi thử thêm một lần
    localStorage.removeItem("push-registered");
    const registration = await navigator.serviceWorker.getRegistration();
    await (await registration?.pushManager.getSubscription())?.unsubscribe();
    await register();
    return send("/notifications/test");
  }

  const deliveryProblems = {
    throttled: "Trình duyệt đang tạm chặn vì máy này vừa nhận quá nhiều thông báo. Hãy thử lại sau khoảng 15 phút.",
    unreachable: "Máy chủ chưa liên lạc được với dịch vụ thông báo của trình duyệt. Hãy thử lại sau ít phút.",
  };
  const explainDelivery = (result) => (
    deliveryProblems[result] ?? "Dịch vụ thông báo của trình duyệt từ chối máy này. Hãy tắt rồi bật lại thông báo."
  );

  async function enable() {
    if (await Notification.requestPermission() !== "granted") {
      await showState();
      return showNotice("Chưa bật được vì trình duyệt chưa được cho phép hiện thông báo.", { isProblem: true });
    }
    await register();
    await showState();
    const arrival = waitForTest();
    const result = await sendTest();
    if (result !== "accepted") return showNotice(explainDelivery(result), { isProblem: true });
    showNotice("Đã bật thông báo trên máy này.");
    if (!await arrival) {
      showNotice("Đã bật, nhưng thông báo thử chưa tới. Hãy mở mục Thông báo trong menu tài khoản để kiểm tra.", { isProblem: true });
    }
  }

  async function disable() {
    const registration = await navigator.serviceWorker.getRegistration();
    await (await registration?.pushManager.getSubscription())?.unsubscribe();
    localStorage.removeItem("push-registered");
    inviteAgainAfter(365); // đã chủ động tắt
    await send("/notifications/device/remove");
    await showState();
    showNotice("Đã tắt thông báo trên máy này.");
  }

  // ---------- Trang Thông báo: tự kiểm tra từng chặng ----------

  function showStep(name, result, problem = "") {
    const step = document.querySelector(`[data-push-step="${name}"]`);
    step.dataset.result = result;
    step.querySelector("[data-step-result]").textContent = { waiting: "Đang chờ", ok: "Được", problem: "Chưa được" }[result];
    step.querySelector("[data-step-problem]").textContent = problem;
    return result === "ok";
  }

  async function runCheck() {
    const report = document.querySelector("[data-push-report]");
    const help = document.querySelector("[data-push-help]");
    help.hidden = true;
    for (const name of ["service", "arrival"]) showStep(name, "waiting");
    report.hidden = false;
    const arrival = waitForTest();
    const result = await sendTest();
    if (!showStep("service", result === "accepted" ? "ok" : "problem", result === "accepted" ? "" : explainDelivery(result))) {
      return showStep("arrival", "problem", "Thông báo chưa rời khỏi máy chủ.");
    }
    const hasArrived = await arrival;
    showStep("arrival", hasArrived ? "ok" : "problem", hasArrived ? "" : "Sau 15 giây vẫn chưa tới. Mạng công ty hoặc VPN có thể đang chặn; thử mạng khác, hoặc tắt rồi bật lại thông báo.");
    help.hidden = !hasArrived;
    const platform = [["android", /Android/], ["apple-mobile", /iPhone|iPad/], ["windows", /Windows/], ["mac", /Mac/]]
      .find(([, pattern]) => pattern.test(navigator.userAgent))?.[0];
    document.querySelector(`[data-help-for="${platform}"]`)?.setAttribute("open", "");
  }

  const actions = [["[data-push-enable]", enable], ["[data-push-disable]", disable], ["[data-push-check]", runCheck]];
  document.addEventListener("click", async (event) => {
    const button = event.target.closest("button");
    if (button?.matches("[data-push-later]")) {
      localStorage.removeItem("push-registered");
      inviteAgainAfter(14);
      return showState();
    }
    const action = actions.find(([selector]) => button?.matches(selector))?.[1];
    if (!action) return;
    button.disabled = true;
    try {
      await action();
    } catch (error) {
      console.error("Không đổi được cài đặt thông báo", error);
      await showState();
      showNotice(explainFailure(error), { isProblem: true });
    } finally {
      button.disabled = false;
    }
  });

  showState();
  if (!isSupported) return;

  // ---------- Khi có thông báo ----------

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

  // Bỏ máy đi mà trang vẫn mở thì trình duyệt vẫn coi là đang nhìn, nên phải có người vừa dùng mới tính
  let lastUse = Date.now();
  for (const name of ["pointerdown", "pointermove", "keydown", "scroll", "visibilitychange"]) {
    document.addEventListener(name, () => { lastUse = Date.now(); }, { passive: true, capture: true });
  }
  // Trang chạy nền trên điện thoại mà nhận phần kêu thì thông báo thành im lặng, không bật ra. Để máy tự kêu.
  const canChime = () => !document.hidden || matchMedia("(hover: hover)").matches;

  navigator.serviceWorker.addEventListener("message", (event) => {
    const { type, message, key, path } = event.data;
    if (type === "push-refresh") document.dispatchEvent(new Event("notifications-stale"));
    if (type === "push-received") {
      // Trang chi tiêu nhóm không tự cập nhật, nên đang mở nó vẫn cần báo
      const isPresent = document.hasFocus() && Date.now() - lastUse < 120000;
      const isReading = message.isOnBell && isPresent && isChatOnScreen(message.path);
      const hasPlayed = !isReading && message.playsSound && canChime() && playChime();
      // Đang nhìn vào app thì message-alerts.js báo ngay trong trang, hệ điều hành không báo thêm lần nữa
      const isAlerted = message.isOnBell && isPresent && message.key.startsWith("group-");
      event.ports[0].postMessage({ isShown: isReading || isAlerted, hasPlayed });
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
