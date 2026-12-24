// Thêm người vào nhóm: bấm vào ô số ngày thì chọn luôn mục "... ngày gần đây".
document.addEventListener("focusin", (event) => {
  if (event.target.matches(".history-choices [name=days]")) event.target.closest("label").control.checked = true;
});
