// Ô gõ một dòng ở trang chi tiêu. HTMX lo phần xem trước; ở đây chỉ điền khoản hay ghi vào ô và dọn phần
// xem trước sau khi đã ghi.
const quickEntry = document.querySelector(".quick-entry");
const preview = quickEntry.querySelector(".quick-entry-preview");

document.addEventListener("click", (event) => {
  const link = event.target.closest("[data-fills-line]");
  if (!link || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  const input = quickEntry.elements.line;
  input.value = link.dataset.fillsLine;
  input.dispatchEvent(new Event("input", { bubbles: true })); // xóa câu báo lỗi cũ và xem trước
  input.focus();
});

quickEntry.addEventListener("reset", () => {
  htmx.trigger(preview, "htmx:abort"); // câu trả lời đang trên đường về là của khoản vừa ghi
  preview.replaceChildren();
  quickEntry.querySelector("details").open = false;
});

// Trang mở ra đã có chữ trong ô (bấm khoản hay ghi khi script chưa chạy): đợi HTMX gắn xong rồi xem trước
window.addEventListener("load", () => {
  if (quickEntry.elements.line.value) htmx.trigger(preview, "preview");
});
