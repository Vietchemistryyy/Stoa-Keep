// Chuông thông báo: hỏi máy chủ đều đặn khi trang đang được dùng. Không có JavaScript thì chuông vẫn mở
// được, số trên chuông là số lúc tải trang.
//
// Phần khác của app dùng hai sự kiện trên document:
// - "notifications-stale": vừa đọc tin hay xử lý xong việc gì, chuông cần hỏi lại ngay.
// - "notifications-updated": chuông vừa có số mới, đọc từ các thẻ [data-notification].
(() => {
  const menu = document.getElementById("notification-menu");
  if (!menu) return; // đang dùng mật khẩu tạm

  let lastActivity = Date.now();
  let lastCheck = Date.now();

  const check = () => {
    lastCheck = Date.now();
    htmx.trigger(menu, "check-notifications");
  };
  // Hỏi mỗi 20 giây, chậm lại sau 2 phút, dừng hẳn sau 10 phút không ai đụng tới hoặc khi thẻ bị ẩn, để
  // máy chủ và database miễn phí được ngủ. Có người dùng lại thì nhịp kế tiếp hỏi ngay.
  setInterval(() => {
    const quietMinutes = (Date.now() - lastActivity) / 60000;
    if (document.hidden || quietMinutes >= 10) return;
    if (Date.now() - lastCheck >= (quietMinutes < 2 ? 20000 : 60000)) check();
  }, 1000);

  const noteActivity = () => { lastActivity = Date.now(); };
  for (const name of ["pointerdown", "pointermove", "keydown", "scroll", "visibilitychange"]) {
    document.addEventListener(name, noteActivity, { passive: true, capture: true });
  }
  document.addEventListener("notifications-stale", check);
  document.addEventListener("form-saved", check); // ví dụ admin vừa đánh dấu góp ý đã xử lý

  // Chuông tự hỏi chứ không phải người dùng bấm, nên lỗi thì im lặng chờ lần sau. Hết phiên đăng nhập
  // cũng không kéo người đang viết dở sang trang đăng nhập. Các sự kiện dừng ở đây để script của trang
  // không tưởng nội dung trang vừa được thay.
  menu.addEventListener("htmx:afterRequest", (event) => event.stopPropagation());
  menu.addEventListener("htmx:beforeSwap", (event) => {
    event.stopPropagation();
    if (new URL(event.detail.xhr.responseURL).pathname !== "/partials/notifications") event.detail.shouldSwap = false;
  });
  menu.addEventListener("htmx:afterSwap", (event) => {
    event.stopPropagation();
    document.getElementById("notification-status").textContent = menu.querySelector("summary").ariaLabel;
    document.dispatchEvent(new Event("notifications-updated"));
  });
})();
