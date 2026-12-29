// Khung chat nhỏ ở góc dưới mọi trang: mở ra, thu lại, và nhớ đang xem nhóm nào khi sang trang khác. Nội dung
// do HTMX tải từ module nhóm; gửi và nhận tin nằm ở các file group-*.js.
//
// Khung cũng mở được ở cửa sổ riêng (/groups/window). Cửa sổ đó và các trang đang mở báo cho nhau qua kênh "chat":
// - "is-open": cửa sổ riêng đang mở, gửi lúc mở và khi có trang hỏi "is-anyone-open".
// - "closed": cửa sổ riêng vừa đóng.
// - "replaced": một trang vừa mở cửa sổ mới vì không gọi lại được cửa sổ cũ, cửa sổ cũ tự đóng.
// - "read": vừa đọc tin trong cửa sổ riêng, chuông ở các trang khác cần hỏi lại.
// - "find-chat-page": cửa sổ riêng tìm thẻ đang mở trang Chat, thẻ đó đáp "chat-page-found".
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
  // Danh sách chat hoặc một cuộc trò chuyện, không tính các trang có form như tạo nhóm hay thêm hóa đơn
  function isChatPage(address) {
    return /^\/groups(\/\d+)?$/.test(address.pathname);
  }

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

  // Trình duyệt không cho cửa sổ riêng chuyển sang thẻ do người dùng tự mở. Thẻ đó tự đổi tên để dễ nhận ra.
  if (isChatPage(location)) {
    const title = document.title.replace(/^\(\d+\+?\) /, ""); // số tin chưa đọc do notifications.js thêm vào
    channel.addEventListener("message", ({ data }) => {
      if (data !== "find-chat-page") return;
      channel.postMessage("chat-page-found");
      document.title = "Chat ở đây - Stoa Keep";
      addEventListener("focus", () => { document.title = title; }, { once: true });
    });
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
  let lastTab = null; // thẻ mở gần nhất từ cửa sổ riêng
  let isSearching = false; // đang hỏi các thẻ khác xem có trang Chat không
  let foundChatPage = false;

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
    channel.addEventListener("message", ({ data }) => { if (data === "chat-page-found") foundChatPage = true; });
    // Trang Chat, tạo nhóm hay tin cũ mở ở thẻ khác; cửa sổ này luôn chỉ có khung chat. Nghe ở window để các script
    // khác nhận cú bấm trước.
    addEventListener("click", (event) => {
      const link = event.target.closest("a[href]:not([hx-get], [download])");
      if (!link || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey) return;
      link.target = "_blank";
      if (link.origin !== location.origin) return;
      event.preventDefault();
      showInTab(link);
    });
    const remembered = JSON.parse(sessionStorage.getItem("chat-window"))?.address;
    if (remembered && remembered !== groupList) load(remembered);
  }

  // Dùng lại thẻ đang có trang Chat: thẻ đã mở ra cửa sổ này, rồi tới thẻ mở từ đây lần trước. Không có thì mới mở
  // thẻ mới, nên bấm bao nhiêu lần cũng chỉ có một thẻ.
  async function showInTab(link) {
    if (isSearching) return;
    const openTab = [window.opener, lastTab].find((tab) => canShow(tab, link));
    if (openTab) {
      // Từ danh sách chat thì chỉ cần quay lại trang Chat, đang ở cuộc trò chuyện nào giữ nguyên cuộc đó
      if (openTab.location.href !== link.href && link.pathname !== "/groups") openTab.location.assign(link.href);
      // Chrome không cho focus() đưa thẻ đã mở ra cửa sổ này lên, nhưng cho mở lại một thẻ theo tên
      openTab.name ||= `stoa-keep-${Date.now()}`;
      window.open("", openTab.name)?.focus();
      return;
    }
    if (isChatPage(link)) {
      isSearching = true;
      foundChatPage = false;
      channel.postMessage("find-chat-page");
      await new Promise((resolve) => { setTimeout(resolve, 200); });
      isSearching = false;
      if (foundChatPage) return showNotice("Trang Chat đang mở sẵn. Hãy bấm sang thẻ có tên \"Chat ở đây\" trên trình duyệt.");
    }
    lastTab = window.open(link.href, "_blank");
    if (!lastTab) showNotice("Trình duyệt đang chặn thẻ mới. Hãy cho phép cửa sổ bật lên cho trang này rồi thử lại.");
  }

  // Thẻ đang ở mục khác thì không lấy lại, để khỏi mất thứ đang làm dở ở đó
  function canShow(tab, link) {
    if (!tab || tab.closed) return false;
    try {
      const isLoading = tab.location.href === "about:blank";
      return isLoading || tab.location.href === link.href || isChatPage(tab.location) && isChatPage(link);
    } catch (error) {
      if (error.name === "SecurityError") return false; // thẻ đã sang trang web khác
      throw error;
    }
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
