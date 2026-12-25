// Cột thông tin của cuộc trò chuyện: ẩn sẵn, bấm tên hoặc nút thông tin thì mở, bấm lại, bấm nút đóng hoặc Esc thì
// đóng. Điện thoại không có cột này nên đường dẫn mở trang thông tin như thường.
(() => {
  const info = document.getElementById("chat-info");
  if (!info) return;
  const button = document.getElementById("info-button");
  const closeExpenses = () => document.querySelector("#group-expense-sheet [data-closes-expenses]")?.click();

  const show = (isOpen) => {
    info.hidden = !isOpen;
    button.setAttribute("aria-expanded", isOpen);
  };
  const close = () => {
    show(false);
    button.focus({ preventScroll: true });
  };

  // Lưu xong một form trong cột thì trang tải lại; cột đang mở phải còn mở để làm tiếp, ví dụ mời ra vài người
  let hasSubmitted = false;
  info.addEventListener("submit", (event) => { hasSubmitted ||= event.target.matches("[data-inline-messages]"); });
  addEventListener("pagehide", () => {
    if (hasSubmitted && !info.hidden) sessionStorage.setItem("open-chat-info", location.pathname);
  });
  const reopened = sessionStorage.getItem("open-chat-info");
  sessionStorage.removeItem("open-chat-info");
  show(!info.hidden || reopened === location.pathname);

  document.addEventListener("click", (event) => {
    if (event.target.closest("[data-closes-info]")) return close();
    if (!event.target.closest("[data-opens-info]") || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (!matchMedia("(min-width: 861px)").matches) return; // khớp với groups.css
    event.preventDefault();
    if (!info.hidden) return close();
    closeExpenses(); // bảng chi tiêu và cột thông tin dùng chung chỗ bên phải
    show(true);
    info.querySelector("[data-closes-info]").focus({ preventScroll: true });
  });

  htmx.onLoad((content) => {
    if (content.matches?.(".expense-sheet")) show(false);
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.isComposing || event.defaultPrevented || !info.contains(event.target)) return;
    if (event.target.matches("select:open") || info.querySelector(".delete-task[open]") || document.querySelector(":popover-open")) return;
    close();
  }, { capture: true });
})();
