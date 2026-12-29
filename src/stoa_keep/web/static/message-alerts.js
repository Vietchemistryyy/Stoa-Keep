// Báo tin nhắn mới ngay trong trang, dù đang ở màn nào: một thẻ nhỏ có tên người gửi, bấm vào là mở cuộc trò
// chuyện. Số tin lấy từ chuông; tin nào được báo và báo thế nào do máy chủ quyết định (tạm im, tắt chuông, ẩn nội
// dung). push-notifications.js dùng chung hai hàm đầu file.

// Hai nốt ngắn. Trình duyệt không cho trang tự kêu khi người dùng chưa bấm gì trên trang.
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

// Cuộc trò chuyện đang hiện: trang lớn, khung chat nhỏ hoặc cửa sổ chat
function isChatOnScreen(path) {
  const openChat = document.querySelector(`[data-window-address="${CSS.escape(path)}/partials/window"]`);
  return location.pathname === path || Boolean(openChat?.checkVisibility());
}

(() => {
  const menu = document.getElementById("notification-menu");
  const place = document.querySelector("[data-message-alerts]");
  if (!menu || !place) return; // đang dùng mật khẩu tạm

  // Số tin đã biết được giữ qua các lần chuyển trang, để tin tới đúng lúc chuyển trang vẫn được báo. Lần đầu mở
  // app, hoặc quay lại sau ít nhất 5 phút, thì các tin bị bỏ lỡ được gom vào một thẻ.
  const { login } = menu.dataset;
  function recallCounts() {
    const kept = JSON.parse(sessionStorage.getItem("known-message-counts"));
    return kept?.login === login ? kept.counts : null;
  }

  let left = null; // lúc rời trang và số tin đã biết khi đó
  let returnsUntil = 0; // vừa quay lại: chờ chuông hỏi xong số mới
  function noteLeaving() {
    if (document.hidden) {
      left = { at: Date.now(), known: sessionStorage.getItem("known-message-counts") };
    } else if (left?.known && Date.now() - left.at >= 5 * 60000) {
      // Tin đã báo ngoài trang trong lúc đi vắng vẫn có thể bị bỏ lỡ, nên so với lúc rời đi
      sessionStorage.setItem("known-message-counts", left.known);
      returnsUntil = Date.now() + 15000;
    }
  }

  function dropEmptyMissedCard() {
    const card = place.querySelector("[data-missed-messages]");
    if (!card?.querySelector("[data-message-alert]")) card?.remove();
  }

  function announceNewMessages() {
    const items = [...menu.querySelectorAll('[data-notification^="group-"]')];
    const counts = Object.fromEntries(items.map((item) => [item.dataset.notification, Number(item.dataset.count)]));
    for (const alert of place.querySelectorAll("[data-message-alert]")) {
      if (!counts[alert.dataset.messageAlert]) alert.remove(); // vừa đọc ở nơi khác
    }
    dropEmptyMissedCard();
    // Thẻ đang ẩn thì để dành tới lúc quay lại, trừ khi thông báo ngoài trang đã báo rồi
    if (document.hidden && document.documentElement.dataset.push !== "on") return;
    const known = recallCounts();
    sessionStorage.setItem("known-message-counts", JSON.stringify({ login, counts }));
    if (document.hidden) return;
    const newItems = items.filter((item) => counts[item.dataset.notification] > (known?.[item.dataset.notification] ?? 0) && !isChatOnScreen(item.pathname));
    if (!newItems.length) return;
    if (!known || Date.now() < returnsUntil) return showMissedMessages();
    for (const item of newItems) announce(item.dataset.notification, item.pathname);
  }

  // HTML của một thẻ; null là không có gì cần báo: đã đọc, đang tạm im hoặc đã tắt chuông
  async function loadCard(address) {
    try {
      const response = await fetch(address);
      if (response.status !== 200 || response.redirected) return null;
      const holder = document.createElement("template");
      holder.innerHTML = await response.text();
      return holder.content.firstElementChild;
    } catch {
      return null; // mất mạng: chuông vẫn có số
    }
  }

  // Người vừa vào lại có thể chưa nhìn tới, nên thẻ này ở lại tới khi được đóng hoặc đã đọc hết
  async function showMissedMessages() {
    const card = await loadCard("/groups/partials/missed");
    if (!card) return;
    place.replaceChildren(card); // các thẻ cũ cũng là tin chưa đọc, đã có trong thẻ này
    card.addEventListener("click", (event) => {
      const link = event.target.closest("a");
      if (event.target.closest("button") || link?.matches(".more-missed")) return card.remove();
      link?.remove();
      dropEmptyMissedCard();
    });
  }

  async function announce(key, path) {
    const alert = await loadCard(`${path}/partials/alert`);
    if (!alert) return;
    place.querySelector(`[data-message-alert="${CSS.escape(key)}"]`)?.remove();
    dropEmptyMissedCard();
    place.append(alert);
    while (place.children.length > 3) place.firstElementChild.remove();

    // Đang đưa chuột hoặc con trỏ vào thì chưa ẩn
    let timer;
    const hideLater = () => { timer = setTimeout(() => animateNotice(alert, { opacity: 0 }, () => alert.remove()), 20000); };
    const keep = () => clearTimeout(timer);
    for (const name of ["pointerenter", "focusin"]) alert.addEventListener(name, keep);
    for (const name of ["pointerleave", "focusout"]) alert.addEventListener(name, () => { keep(); hideLater(); });
    hideLater();
    alert.addEventListener("click", (event) => { if (event.target.closest("a, button")) alert.remove(); });

    // Đã bật thông báo ngoài trang thì tiếng do push-notifications.js phát
    const isSilent = document.documentElement.dataset.push === "on" || !document.hasFocus();
    if ("playsSound" in alert.dataset && !isSilent) playChime();
  }

  document.addEventListener("notifications-updated", announceNewMessages);
  document.addEventListener("visibilitychange", () => { noteLeaving(); announceNewMessages(); });
  announceNewMessages();
})();
