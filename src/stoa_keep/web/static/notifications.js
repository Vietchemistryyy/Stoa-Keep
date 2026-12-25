// Chuông thông báo: hỏi máy chủ đều đặn khi trang còn mở. Không có JavaScript thì chuông vẫn mở
// được, số trên chuông là số lúc tải trang.
//
// Phần khác của app dùng hai sự kiện trên document:
// - "notifications-stale": vừa đọc tin hay xử lý xong việc gì, chuông cần hỏi lại ngay.
// - "notifications-updated": chuông vừa có số mới, đọc từ các thẻ [data-notification].
// Thông báo bật ra ngoài trang nằm ở push-notifications.js.
(() => {
  const menu = document.getElementById("notification-menu");
  if (!menu) return; // đang dùng mật khẩu tạm

  const check = () => htmx.trigger(menu, "check-notifications");

  // Mỗi 5 giây khi trang đang được dùng, 20 giây khi không, hỏi máy chủ mã thay đổi; mã khác lần trước mới tính
  // lại thông báo. Hỏi mã không đụng tới
  // database, nên thẻ bị ẩn hay để yên vẫn hỏi được để số trên tiêu đề còn đúng. Dừng sau 12 giờ không ai đụng
  // tới. Có người dùng lại thì nhịp kế tiếp hỏi ngay.
  let lastActivity = Date.now();
  let lastAsked = Date.now();
  let knownMarker = null;
  let isAsking = false;
  async function askForChanges() {
    lastAsked = Date.now();
    isAsking = true;
    try {
      const response = await fetch("/notifications/change-marker", { cache: "no-store" });
      const marker = await response.text();
      if (!response.ok || marker === knownMarker) return;
      knownMarker = marker;
      check();
    } catch {
      // Mất mạng: nhịp sau hỏi lại
    } finally {
      isAsking = false;
    }
  }
  setInterval(() => {
    if (isAsking || Date.now() - lastActivity >= 12 * 3600000) return;
    const isInUse = !document.hidden && Date.now() - lastActivity < 120000;
    if (Date.now() - lastAsked >= (isInUse ? 5000 : 20000)) askForChanges();
  }, 1000);

  const noteActivity = () => { lastActivity = Date.now(); };
  for (const name of ["pointerdown", "pointermove", "keydown", "scroll", "visibilitychange"]) {
    document.addEventListener(name, noteActivity, { passive: true, capture: true });
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden) lastAsked = 0; }); // vừa quay lại thẻ

  // Số chưa xem trên tiêu đề thẻ, để đang ở thẻ khác vẫn thấy: "(1) Chat - Stoa Keep". HTMX đặt lại tiêu đề
  // sau mỗi lần thay nội dung trang, nên phải theo dõi để thêm số lại.
  let pageTitle = document.title;
  let shownTitle = pageTitle;
  const showCountInTitle = () => {
    if (document.title !== shownTitle) pageTitle = document.title;
    const total = menu.querySelector(".notification-total")?.textContent;
    shownTitle = total ? `(${total}) ${pageTitle}` : pageTitle;
    if (document.title !== shownTitle) document.title = shownTitle;
  };
  showCountInTitle();
  new MutationObserver(showCountInTitle).observe(document.querySelector("title"), { childList: true });

  document.addEventListener("notifications-stale", check);
  document.addEventListener("form-saved", check); // ví dụ admin vừa đánh dấu góp ý đã xử lý

  // Chuông tự hỏi chứ không phải người dùng bấm, nên lỗi thì im lặng chờ lần sau. Hết phiên đăng nhập
  // cũng không kéo người đang viết dở sang trang đăng nhập. Các sự kiện dừng ở đây để script của trang
  // không tưởng nội dung trang vừa được thay.
  menu.addEventListener("htmx:afterRequest", (event) => {
    event.stopPropagation();
    if (!event.detail.successful) knownMarker = null; // chưa lấy được thông báo, nhịp sau thử lại
  });
  menu.addEventListener("htmx:beforeSwap", (event) => {
    event.stopPropagation();
    if (new URL(event.detail.xhr.responseURL).pathname !== "/partials/notifications") event.detail.shouldSwap = false;
  });
  menu.addEventListener("htmx:afterSwap", (event) => {
    event.stopPropagation();
    document.getElementById("notification-status").textContent = menu.querySelector("summary").ariaLabel;
    showCountInTitle();
    document.dispatchEvent(new Event("notifications-updated"));
  });
})();
