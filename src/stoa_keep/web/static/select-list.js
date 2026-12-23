// Danh sách của ô chọn luôn xổ xuống dưới (xem "Ô chọn" trong style.css). Ô nằm gần đáy màn hình thì
// cuộn lên cho danh sách đủ chỗ. Chỉ cuộn sau khi đã nhả chuột hoặc phím, để không chọn nhầm một dòng.
if (CSS.supports("appearance", "base-select")) {
  for (const eventName of ["click", "keyup"]) {
    document.addEventListener(eventName, (event) => {
      const select = event.target.closest?.("select:open");
      if (!select) return;
      const listHeight = Math.min(select.options.length * select.options[0].offsetHeight + 24, 352);
      const missingHeight = select.getBoundingClientRect().bottom + listHeight + 24 - innerHeight;
      if (missingHeight <= 0) return;
      const isCalm = matchMedia("(prefers-reduced-motion: reduce)").matches;
      const scroller = select.closest("dialog") ?? window;
      scroller.scrollBy({ top: missingHeight, behavior: isCalm ? "instant" : "smooth" });
    });
  }
}
