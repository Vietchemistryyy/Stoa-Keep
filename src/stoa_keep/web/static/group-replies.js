// Trả lời một tin: bấm nút ở tin thì tin đó hiện trên ô viết và được gửi kèm. Không có JavaScript thì nút là
// đường dẫn mở lại trang với khung này đã điền sẵn.
htmx.onLoad((content) => {
  const bar = content.querySelector("#reply-bar");
  if (!bar) return; // không có cuộc trò chuyện, hoặc đang xem lại các tin cũ
  const field = document.getElementById("reply-to");
  const editor = document.getElementById("message-editor");
  const stopReplying = () => {
    bar.hidden = true;
    field.value = "";
  };

  document.getElementById("message-list").addEventListener("click", (event) => {
    const button = event.target.closest("[data-replies-to]");
    if (!button) return;
    event.preventDefault();
    const message = button.closest(".message");
    bar.querySelector("strong").textContent = message.querySelector(".message-about strong").textContent;
    const body = message.querySelector(".message-body");
    const quoted = body?.cloneNode(true);
    // Đoạn trích chỉ để đọc, nên tên được nhắc trở lại là chữ
    for (const name of quoted?.querySelectorAll(".mentioned-person") ?? []) name.replaceWith(...name.childNodes);
    bar.querySelector(".quoted-text").replaceChildren(...(quoted?.childNodes ?? ["Ảnh"]));
    field.value = button.dataset.repliesTo;
    bar.hidden = false;
    editor.focus();
  });
  bar.querySelector("a").addEventListener("click", (event) => {
    event.preventDefault();
    stopReplying();
    editor.focus();
  });
  // Phím Esc bỏ phần trả lời trước, bấm lần nữa mới đóng khung chat
  editor.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.defaultPrevented || event.isComposing || bar.hidden) return;
    event.preventDefault();
    event.stopPropagation();
    stopReplying();
  });
  document.getElementById("message-form").addEventListener("message-sent", stopReplying);
});
