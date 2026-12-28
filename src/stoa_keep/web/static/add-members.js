// Chọn người vào nhóm, khi thêm người và khi tạo nhóm.
// Bấm vào ô số ngày thì chọn luôn mục "... ngày gần đây"
document.addEventListener("focusin", (event) => {
  if (event.target.matches(".history-choices [name=days]")) event.target.closest("label").control.checked = true;
});

// Trang tạo nhóm: ghi rõ đã chọn những ai ngay trên nút tạo
const chosenPeople = document.getElementById("chosen-people");
if (chosenPeople) {
  const choices = document.getElementById("people-choices");
  const showChosen = () => {
    const names = [...choices.querySelectorAll(":checked")].map((box) => box.closest("label").querySelector("strong").textContent);
    chosenPeople.textContent = names.length ? `Đã chọn ${names.length} người: ${names.join(", ")}` : "Chưa chọn ai. Bạn thêm người sau cũng được.";
    chosenPeople.hidden = false;
  };
  choices.addEventListener("change", showChosen);
  window.addEventListener("pageshow", showChosen); // quay lại trang thì trình duyệt giữ các ô đã chọn
  // Enter trong ô tìm không được tạo nhóm khi còn đang chọn người
  document.getElementById("person").addEventListener("keydown", (event) => {
    if (event.key === "Enter") event.preventDefault();
  });
}
