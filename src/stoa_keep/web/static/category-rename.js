// Mở ô đổi tên thì con trỏ vào luôn ô đó; bấm Esc hoặc "Thôi" thì đóng lại và bỏ chữ đang gõ dở.
for (const details of document.querySelectorAll("details.rename")) {
  const input = details.querySelector("input");
  details.addEventListener("toggle", () => {
    if (details.open) input.select();
    else details.querySelector("form").reset();
  });
  details.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    details.open = false;
    details.querySelector("summary").focus();
  });
}
