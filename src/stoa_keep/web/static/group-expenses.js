// Cột tổng chi tiêu trong cuộc trò chuyện: mở, đóng bằng dải số nợ dưới tên nhóm. HTMX tải nội dung.
(() => {
  const findStrip = () => document.getElementById("group-expense-strip");
  const findSheet = () => document.querySelector("#group-expense-sheet .expense-sheet");

  function close() {
    document.getElementById("group-expense-sheet").replaceChildren();
    findStrip().setAttribute("aria-expanded", "false");
    // Không nợ ai thì trang Chat ẩn dải số nợ, con trỏ bàn phím về lại các tin
    (findStrip().checkVisibility() ? findStrip() : document.querySelector(".message-scroll")).focus({ preventScroll: true });
  }

  // Bảng đang mở mà bấm lại dải số nợ thì đóng, không tải nữa
  document.addEventListener("htmx:beforeRequest", (event) => {
    if (event.target !== findStrip() || !findSheet()) return;
    event.preventDefault();
    close();
  });

  htmx.onLoad((content) => {
    if (!content.matches?.(".expense-sheet")) return;
    findStrip().setAttribute("aria-expanded", "true");
    if (!content.querySelector("[autofocus]")) content.focus({ preventScroll: true });
  });

  document.addEventListener("click", (event) => {
    if (event.target.closest("[data-closes-expenses]")) return close();
    const link = event.target.closest("[data-opens-expenses]");
    if (!link || !findStrip() || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    if (!findSheet()) findStrip().click();
    else if (link.closest(".conversation-header")) close(); // nút ở đầu cuộc trò chuyện: bấm lại thì đóng
  });

  // Nghe trước khung chat nhỏ: Esc đóng bảng này trước, bấm lần nữa mới thu nhỏ khung chat
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.isComposing || !findSheet()) return;
    if (!event.target.closest("#group-expense-sheet, #group-expense-strip")) return;
    if (event.target.matches("select:open")) return;
    event.stopPropagation();
    close();
  }, { capture: true });
})();
