// Sửa một tin của mình: bấm cây bút thì ô viết chứa chữ của tin đó, gửi đi là lưu. Chữ đang viết dở được giữ
// lại và hiện lại khi sửa xong hoặc thôi sửa. Cần JavaScript, nên nút cây bút chỉ hiện khi script chạy.
htmx.onLoad((content) => {
  const bar = content.querySelector("#edit-bar");
  if (!bar) return; // không có cuộc trò chuyện, hoặc đang xem lại các tin cũ
  const form = document.getElementById("message-form");
  const field = document.getElementById("message");
  const editor = document.getElementById("message-editor");
  const sendButton = form.querySelector(".send-button");
  const fileInput = document.getElementById("message-image");
  let draft = "";

  const write = (text) => editor.dispatchEvent(new CustomEvent("text-replaced", { detail: text }));
  const showEditing = (messageId) => {
    if (messageId) form.dataset.edits = messageId;
    else delete form.dataset.edits;
    bar.hidden = !messageId;
    fileInput.disabled = Boolean(messageId); // ảnh đã chọn cho tin đang viết dở thì ở lại chờ
    sendButton.title = messageId ? "Lưu" : "Gửi";
    sendButton.querySelector(".visually-hidden").textContent = sendButton.title;
    const problem = document.getElementById("message-message");
    if (problem) problem.hidden = true;
  };
  const stopEditingMessage = () => {
    if (!form.dataset.edits) return;
    showEditing(null);
    write(draft);
  };

  document.getElementById("message-list").addEventListener("click", (event) => {
    if (event.target.closest("[data-replies-to]")) return stopEditingMessage();
    const button = event.target.closest("[data-edits]");
    if (!button) return;
    const replyBar = document.getElementById("reply-bar");
    if (!replyBar.hidden) replyBar.querySelector("a").click();
    if (!form.dataset.edits) draft = field.value;
    showEditing(button.dataset.edits);
    write(document.getElementById(`text-${button.dataset.edits}`).dataset.text);
    editor.focus();
    getSelection().selectAllChildren(editor);
    getSelection().collapseToEnd();
  });
  bar.querySelector("button").addEventListener("click", () => {
    stopEditingMessage();
    editor.focus();
  });
  // Phím Esc thôi sửa trước, bấm lần nữa mới đóng khung chat
  editor.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.defaultPrevented || event.isComposing || bar.hidden) return;
    event.preventDefault();
    event.stopPropagation();
    stopEditingMessage();
  });
  form.addEventListener("htmx:configRequest", (event) => {
    if (event.target !== form || !form.dataset.edits) return;
    event.detail.path = event.detail.path.replace("/partials/changes", `/partials/messages/${form.dataset.edits}/edit`);
  });
  form.addEventListener("message-edited", stopEditingMessage);
});
