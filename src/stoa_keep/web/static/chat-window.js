// Khung chat nhỏ ở góc dưới mọi trang: mở ra, thu lại, và nhớ đang xem nhóm nào khi sang trang khác. Nội dung
// do HTMX tải từ module nhóm; gửi và nhận tin nằm ở các file group-*.js.
//
// Khung cũng mở được ở cửa sổ riêng (/groups/window). Cửa sổ đó và các trang đang mở báo cho nhau qua kênh "chat":
// - "is-open": cửa sổ riêng đang mở, gửi lúc mở và khi có trang hỏi "is-anyone-open".
// - "closed": cửa sổ riêng vừa đóng.
// - "replaced": một trang vừa mở cửa sổ mới vì không gọi lại được cửa sổ cũ, cửa sổ cũ tự đóng.
// - "read": vừa đọc tin trong cửa sổ riêng, chuông ở các trang khác cần hỏi lại.
(() => {
  // Trạng thái nhớ theo thẻ trình duyệt, chỉ gồm đường dẫn chứ không có nội dung tin
  const remember = (address, isOpen) => sessionStorage.setItem("chat-window", JSON.stringify({ address, isOpen }));

  const channel = new BroadcastChannel("chat");
  let hasDetachedWindow = false;

  function openDetached(address) {
    if (address) remember(address, false); // cửa sổ mới chép sessionStorage nên mở đúng cuộc trò chuyện này
    const size = "popup,width=420,height=680";
    const detached = window.open("", "stoa-keep-chat", `${size},left=${screen.availWidth - 450},top=${screen.availHeight - 760}`);
    if (!detached) return showNotice("Trình duyệt đang chặn cửa sổ mới. Hãy cho phép cửa sổ bật lên cho trang này rồi thử lại.");
    if (detached.location.href === "about:blank") {
      channel.postMessage("replaced");
      detached.location.replace("/groups/window");
    } else if (address) {
      detached.postMessage({ chatAddress: address }, location.origin);
    }
    detached.focus();
  }
  channel.addEventListener("message", ({ data }) => {
    if (data === "read") document.dispatchEvent(new Event("notifications-stale"));
  });
  // Điện thoại không có cửa sổ riêng
  if (matchMedia("(min-width: 861px) and (pointer: fine)").matches) {
    for (const button of document.querySelectorAll("[data-detaches-chat]")) button.hidden = false;
  }

  // Từ trang lớn của nhóm về khung nhỏ
  const shrinkLink = document.querySelector("[data-shrinks-chat]");
  if (shrinkLink) {
    shrinkLink.hidden = false;
    shrinkLink.addEventListener("click", () => remember(shrinkLink.dataset.shrinksChat, true));
  }

  const chatWindow = document.getElementById("chat-window");
  if (!chatWindow) { // đang ở trang lớn của nhóm, hoặc đang dùng mật khẩu tạm
    const button = document.querySelector("[data-detaches-chat]");
    button?.addEventListener("click", () => openDetached(button.dataset.detachesChat));
    return;
  }
  const isDetached = chatWindow.hasAttribute("data-is-detached");
  const panel = document.getElementById("chat-window-panel");
  const content = document.getElementById("chat-window-content");
  const toggle = document.getElementById("chat-toggle");
  const groupList = "/groups/partials/window";
  const fillsScreen = matchMedia("(max-width: 860px)"); // khớp với groups.css
  let address = null; // nội dung đang có trong khung
  let wantsFocus = false;

  // Script của các trang khác nghe sự kiện HTMX trên cả document, ví dụ để bỏ nút "Hoàn tác" sau một thao
  // tác mới. Chuyện trong khung chat không liên quan tới chúng, trừ lỗi và việc hết phiên đăng nhập.
  for (const name of ["htmx:beforeSend", "htmx:afterSwap", "htmx:afterSettle"]) {
    chatWindow.addEventListener(name, (event) => event.stopPropagation());
  }
  chatWindow.addEventListener("htmx:beforeSwap", (event) => {
    if (new URL(event.detail.xhr.responseURL).pathname !== "/login") event.stopPropagation();
  });
  chatWindow.addEventListener("htmx:afterRequest", (event) => {
    if (event.detail.successful) return event.stopPropagation();
    if (event.detail.target !== content) return;
    if (event.detail.xhr.status === 404 && address !== groupList) { // vừa bị mời ra khỏi nhóm đang nhớ
      event.stopPropagation();
      load(groupList);
    } else if (!address) {
      collapse(); // chưa có gì để hiện
    }
  });

  function load(newAddress) {
    htmx.ajax("GET", newAddress, { source: content, target: content, swap: "innerHTML" });
  }

  content.addEventListener("htmx:afterSwap", (event) => {
    if (event.detail.target !== content) return;
    address = content.querySelector("[data-window-address]").dataset.windowAddress;
    remember(address, !isDetached && !panel.hidden);
    if (address !== groupList) document.dispatchEvent(new Event("notifications-stale")); // vừa đọc tin
  });
  content.addEventListener("htmx:afterSettle", (event) => {
    if (event.detail.target !== content || !wantsFocus) return;
    wantsFocus = false;
    focusInside();
  });

  // Trên điện thoại không đưa con trỏ vào ô viết, để bàn phím khỏi bật lên che các tin
  function focusInside() {
    const editor = matchMedia("(pointer: fine)").matches && content.querySelector("#message-editor");
    (editor || panel).focus({ preventScroll: true });
  }

  function open(newAddress) {
    if (hasDetachedWindow) return openDetached(newAddress);
    panel.hidden = false;
    toggle.hidden = true;
    fitScreen();
    remember(newAddress, true);
    if (newAddress === address && address !== groupList) return focusInside();
    wantsFocus = true;
    load(newAddress);
  }

  function collapse() {
    if (isDetached) return;
    panel.hidden = true;
    toggle.hidden = false;
    remember(address ?? groupList, false);
    toggle.focus({ preventScroll: true });
  }

  // Bấm lại vào nhóm hay nút quay lại trong khung thì con trỏ bàn phím không được rơi ra ngoài
  content.addEventListener("click", (event) => { if (event.target.closest("[hx-get][hx-target]")) wantsFocus = true; });

  // Bấm một tin trên chuông, hay thẻ báo tin mới, thì mở khung ngay tại trang đang xem
  document.addEventListener("click", (event) => {
    const link = event.target.closest('a[data-notification^="group-"], a[data-opens-chat]');
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    link.closest("details")?.removeAttribute("open");
    (isDetached ? load : open)(`${link.pathname}/partials/window`);
  });

  if (isDetached) {
    followPages();
    return;
  }

  toggle.addEventListener("click", () => {
    if (hasDetachedWindow) return openDetached(); // chỉ đưa cửa sổ lên, không đổi cuộc trò chuyện ở đó
    open(JSON.parse(sessionStorage.getItem("chat-window"))?.address ?? groupList);
  });
  panel.querySelector("[data-collapses-chat]").addEventListener("click", collapse);
  panel.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.isComposing) return;
    if (panel.querySelector(":popover-open, .delete-task[open]")) return; // Esc đóng phần đó trước
    collapse();
  });
  panel.querySelector("[data-detaches-chat]").addEventListener("click", () => {
    const current = address;
    collapse();
    openDetached(current);
  });
  channel.addEventListener("message", ({ data }) => {
    if (data === "closed") hasDetachedWindow = false;
    if (data === "is-open") {
      hasDetachedWindow = true;
      if (!panel.hidden) collapse();
    }
  });
  channel.postMessage("is-anyone-open");

  function showUnread() {
    const counts = [...document.querySelectorAll('[data-notification^="group-"]')].map((item) => Number(item.dataset.count));
    const total = counts.reduce((sum, count) => sum + count, 0);
    const badge = document.getElementById("chat-unread");
    badge.hidden = !total;
    badge.firstElementChild.textContent = total > 99 ? "99+" : total;
  }
  document.addEventListener("notifications-updated", showUnread);
  showUnread();

  // Bàn phím điện thoại che một phần màn hình: khung chỉ chiếm phần còn thấy được
  function fitScreen() {
    const isFull = fillsScreen.matches && !panel.hidden;
    panel.style.top = isFull ? `${visualViewport.offsetTop}px` : "";
    panel.style.height = isFull ? `${visualViewport.height}px` : "";
  }
  visualViewport.addEventListener("resize", fitScreen);
  visualViewport.addEventListener("scroll", fitScreen);
  fillsScreen.addEventListener("change", fitScreen);

  // Phần chỉ chạy ở cửa sổ riêng
  function followPages() {
    channel.addEventListener("message", ({ data }) => {
      if (data === "is-anyone-open") channel.postMessage("is-open");
      if (data === "replaced") window.close();
    });
    channel.postMessage("is-open");
    addEventListener("pagehide", () => channel.postMessage("closed"));
    addEventListener("message", (event) => {
      if (event.origin === location.origin && event.data.chatAddress) load(event.data.chatAddress);
    });
    document.addEventListener("notifications-stale", () => channel.postMessage("read"));
    // Trang Chat, tạo nhóm hay tin cũ mở ở thẻ khác; cửa sổ này luôn chỉ có khung chat
    document.addEventListener("click", (event) => {
      const link = event.target.closest("a[href]:not([hx-get])");
      if (link) link.target = "_blank";
    }, { capture: true });
    const remembered = JSON.parse(sessionStorage.getItem("chat-window"))?.address;
    if (remembered && remembered !== groupList) load(remembered);
  }

  // Sang trang khác thì khung vẫn mở như cũ. Trên điện thoại khung che cả trang nên không tự mở.
  toggle.hidden = false;
  const remembered = JSON.parse(sessionStorage.getItem("chat-window"));
  if (remembered?.isOpen && !fillsScreen.matches) {
    panel.hidden = false;
    toggle.hidden = true;
    load(remembered.address);
  }
})();
