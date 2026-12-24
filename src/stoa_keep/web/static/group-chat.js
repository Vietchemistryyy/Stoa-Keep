// Trang của một nhóm: hỏi máy chủ tin mới đều đặn, gửi bằng phím Enter, giữ chỗ đang đọc. HTMX lo việc gửi
// và thay nội dung. Không có JavaScript thì form vẫn gửi được, muốn thấy tin mới thì tải lại trang.
(() => {
  const form = document.getElementById("message-form");
  if (!form) return; // đang xem lại các tin cũ
  const field = document.getElementById("message");
  const editor = document.getElementById("message-editor");
  const checker = document.getElementById("message-check");
  const pausedNotice = document.getElementById("updates-paused");
  const scroller = document.querySelector(".message-scroll");

  const scrollToLatest = () => { scroller.scrollTop = scroller.scrollHeight; };
  scrollToLatest();
  // Mở trang là thấy ngay ô viết, dù cảnh đầu trang cao
  document.getElementById("conversation").scrollIntoView({ block: "end", behavior: "instant" });

  // Hỏi mỗi 4 giây khi trang đang được dùng, chậm lại sau 2 phút, dừng hẳn sau 10 phút không ai đụng tới
  // và không có tin mới. Dừng thì máy chủ và database miễn phí mới được ngủ.
  let lastActivity = Date.now();
  let lastCheck = Date.now();

  const check = () => {
    lastCheck = Date.now();
    htmx.trigger(checker, "check-messages");
  };
  setInterval(() => {
    const quietMinutes = (Date.now() - lastActivity) / 60000;
    pausedNotice.hidden = quietMinutes < 10;
    if (document.hidden || quietMinutes >= 10) return;
    if (Date.now() - lastCheck >= (quietMinutes < 2 ? 4000 : 20000)) check();
  }, 1000);

  const noteActivity = () => {
    const wasPaused = !pausedNotice.hidden;
    lastActivity = Date.now();
    pausedNotice.hidden = true;
    if (wasPaused) check();
  };
  for (const name of ["pointerdown", "pointermove", "keydown", "scroll"]) {
    document.addEventListener(name, noteActivity, { passive: true, capture: true });
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    noteActivity();
    check();
  });

  // Mất mạng vài giây thì lần hỏi sau tự bù, nên không hiện thông báo lỗi chung. Còn 404 là không ở trong
  // nhóm nữa.
  checker.addEventListener("htmx:afterRequest", (event) => {
    event.stopPropagation();
    if (event.detail.xhr.status === 404) location.assign("/groups");
  });

  // Đang đọc tin cũ thì tin mới không kéo trang xuống
  let followsLatest = true;
  document.addEventListener("htmx:beforeSwap", () => {
    followsLatest = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 80;
  });
  document.addEventListener("htmx:afterSwap", (event) => {
    // Cảm xúc hiện thêm một dòng dưới tin cuối cũng không được khuất
    if (event.detail.target.matches(".reactions") && followsLatest) scrollToLatest();
    if (event.detail.target.id !== "message-list") return;
    if (event.detail.requestConfig.elt === checker) lastActivity = Date.now();
    if (followsLatest || event.detail.requestConfig.elt === form) scrollToLatest();
  });

  let sentText = "";
  form.addEventListener("htmx:beforeRequest", () => { sentText = field.value; });
  form.addEventListener("htmx:afterRequest", (event) => {
    if (event.target !== form || !event.detail.successful) return;
    if (field.value === sentText) field.value = ""; // chưa gõ thêm gì trong lúc chờ gửi
    document.getElementById("message-message").hidden = true;
    form.dispatchEvent(new CustomEvent("message-sent"));
    editor.focus();
  });

  // Enter để gửi, Shift+Enter để xuống dòng. Bộ gõ tiếng Việt đang ghép chữ thì Enter là của bộ gõ; trên
  // điện thoại Enter luôn là xuống dòng.
  editor.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    if (matchMedia("(pointer: coarse)").matches) return;
    event.preventDefault();
    if (!form.querySelector("[type=submit]").disabled) form.requestSubmit();
  });
})();
