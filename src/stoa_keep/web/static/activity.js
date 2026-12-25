// Báo máy chủ là đang có người dùng trang, để người khác thấy ai đang hoạt động (ADR-0036). Báo ngay khi mở
// trang hay quay lại thẻ, rồi mỗi phút. Thẻ bị ẩn, hoặc 5 phút không ai đụng tới, thì thôi báo.
(() => {
  if (!document.getElementById("notification-menu")) return; // đang dùng mật khẩu tạm

  let lastUse = Date.now();
  let lastReport = 0;
  const report = async () => {
    if (document.hidden || Date.now() - lastUse >= 300000 || Date.now() - lastReport < 60000) return;
    lastReport = Date.now();
    try {
      const token = document.querySelector('meta[name="csrf-token"]').content;
      const response = await fetch("/activity", { method: "POST", headers: { "X-CSRF-Token": token } });
      // Phần đang hiện trạng thái của người khác nghe sự kiện này để lấy trạng thái mới
      if (response.status === 204) document.body.dispatchEvent(new Event("activity-noted"));
    } catch {
      // Mất mạng: phút sau báo lại
    }
  };
  for (const name of ["pointerdown", "pointermove", "keydown", "scroll", "visibilitychange"]) {
    document.addEventListener(name, () => { lastUse = Date.now(); }, { passive: true, capture: true });
  }
  report();
  setInterval(report, 1000);
})();
