// Bảng chọn emoji của nhóm: thả vào một tin, hoặc chèn `:tên:` vào ô viết. Không có JavaScript thì vẫn bấm
// được cảm xúc đã có và gõ được `:tên:`; các nút mở bảng chỉ hiện khi file này chạy.
(() => {
  const picker = document.getElementById("emoji-picker");
  if (!picker?.showPopover) return;
  document.getElementById("conversation").classList.add("has-emoji-picker");
  let openedBy = null;

  document.addEventListener("click", (event) => {
    const button = event.target.closest(".emoji-button");
    if (!button) return;
    openedBy = button;
    picker.showPopover();
    // Đặt ngay trên nút, thiếu chỗ thì xuống dưới, và luôn nằm trọn trong màn hình
    const anchor = button.getBoundingClientRect();
    const above = anchor.top - picker.offsetHeight - 6;
    const below = Math.min(anchor.bottom + 6, innerHeight - picker.offsetHeight - 8);
    picker.style.top = `${above >= 8 ? above : below}px`;
    picker.style.left = `${Math.max(8, Math.min(anchor.left, innerWidth - picker.offsetWidth - 8))}px`;
    picker.querySelector("button").focus({ preventScroll: true });
  });

  picker.addEventListener("click", (event) => {
    const emoji = event.target.closest("[data-emoji]")?.dataset.emoji;
    if (!emoji) return;
    picker.hidePopover();
    if (openedBy.dataset.writesTo) {
      const field = document.getElementById(openedBy.dataset.writesTo);
      field.setRangeText(`:${emoji}: `, field.selectionStart, field.selectionEnd, "end");
      field.focus();
      return;
    }
    const form = document.getElementById(openedBy.dataset.reactsTo);
    if (!form) return; // tin vừa bị xóa
    htmx.ajax("POST", form.getAttribute("hx-post"), {
      source: form, target: form, swap: "outerHTML", values: { emoji },
    });
  });
})();
