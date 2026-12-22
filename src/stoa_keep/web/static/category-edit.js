// Mở form sửa danh mục thì con trỏ vào luôn ô tên; bấm Esc hoặc "Thôi" thì đóng lại và bỏ chữ đang gõ dở.
// Sự kiện toggle không nổi bọt nên phải nghe ở pha capture.
document.addEventListener("toggle", (event) => {
  const details = event.target;
  if (!details.matches("details.category-edit")) return;
  if (details.open) details.querySelector("input").select();
  else details.querySelector("form").reset();
}, true);

document.addEventListener("keydown", (event) => {
  const details = event.target.closest("details.category-edit[open]");
  if (event.key !== "Escape" || !details) return;
  details.open = false;
  details.querySelector("summary").focus();
});
