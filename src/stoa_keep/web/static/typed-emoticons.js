// Gõ :) hay T_T trong ô viết rồi cách, xuống dòng hoặc gửi thì đổi thành emoji. Backspace ngay sau khi đổi
// trả lại chữ đã gõ. File này nạp trước group-chat.js, và chỉ đổi chữ trong ô viết: máy chủ nhận `:tên:`.
const emoticons = [
  ["cười", /^(?:[:=]-?\)|\^_*\^)$/],
  ["haha", /^(?:[:=]-?\){2,}|[:=]-?D|xD+)$/i],
  ["nháy-mắt", /^;-?\)+$/],
  ["lè-lưỡi", /^[:=]-?P$/i],
  ["hôn", /^[:=]-?\*$/],
  ["buồn", /^[:=]-?\($/],
  ["khóc", /^(?:[:=]-?\({2,}|[:=]'-?\(+|T[_.]+T)$/],
  ["giận", /^>[:=]-?\(+$/],
  ["chán", /^-_+-$/],
  ["wow", /^[:=]-?O$/i],
  ["yêu", /^<3+$/],
];

htmx.onLoad((content) => {
  const editor = content.querySelector("#message-editor");
  if (!editor) return; // không có cuộc trò chuyện, hoặc đang xem lại các tin cũ
  const form = document.getElementById("message-form");
  const pictures = new Map([...document.querySelectorAll("#emoji-picker [data-emoji]")].map((choice) => [choice.dataset.emoji, choice.querySelector("img")]));
  const keptAsText = new Set(); // những chữ người viết đã đòi lại trong tin này
  let justReplaced = null;

  // Ký tự cảm xúc nằm ngay trước `end`. Người Việt hay viết liền "vui quá:))", nên mặt cười và mặt buồn được
  // dính vào chữ đứng trước; các ký tự khác phải đứng riêng để "10:P" hay "x<3" vẫn là chữ.
  function findEmoticon(text, end) {
    const word = text.slice(0, end).match(/\S+$/)?.[0];
    if (!word || word.includes("://")) return null;
    const typed = [word, word.match(/(?<=[\p{L}\p{N}!?.,~])(?:[:=]\)+|:\(+)$/u)?.[0]].find((part) => part && emoticons.some(([, pattern]) => pattern.test(part)));
    if (!typed || keptAsText.has(typed)) return null;
    const [name] = emoticons.find(([, pattern]) => pattern.test(typed));
    return pictures.has(name) ? { typed, picture: pictures.get(name) } : null;
  }

  function replaceBeforeCaret(hasSpace) {
    const { focusNode, focusOffset, isCollapsed } = getSelection();
    if (!isCollapsed || focusNode?.nodeType !== Node.TEXT_NODE || !editor.contains(focusNode)) return;
    if (hasSpace && !/[ \u00a0]/.test(focusNode.data[focusOffset - 1] ?? "")) return;
    const end = focusOffset - (hasSpace ? 1 : 0);
    const found = findEmoticon(focusNode.data, end);
    if (!found) return;
    // Thay qua lệnh soạn thảo để Ctrl+Z vẫn dùng được
    getSelection().setBaseAndExtent(focusNode, end - found.typed.length, focusNode, focusOffset);
    document.execCommand("insertHTML", false, found.picture.outerHTML + (hasSpace ? "&nbsp;" : ""));
    if (hasSpace) justReplaced = { typed: found.typed, node: getSelection().focusNode, offset: getSelection().focusOffset };
  }

  function restoreTyped() {
    const { typed } = justReplaced;
    keptAsText.add(typed);
    getSelection().modify("extend", "backward", "character");
    getSelection().modify("extend", "backward", "character");
    document.execCommand("insertText", false, `${typed} `);
    justReplaced = null;
  }

  editor.addEventListener("input", (event) => {
    justReplaced = null;
    // Bộ gõ tiếng Việt đang ghép chữ thì không chen vào; ghép xong sẽ có compositionend
    if (event.isComposing || !event.inputType?.startsWith("insert") || event.inputType === "insertHTML") return;
    replaceBeforeCaret(true);
  });
  editor.addEventListener("compositionend", () => replaceBeforeCaret(true));
  editor.addEventListener("beforeinput", (event) => {
    if (event.isComposing) return;
    if (["insertParagraph", "insertLineBreak"].includes(event.inputType)) return replaceBeforeCaret(false);
    const { focusNode, focusOffset, isCollapsed } = getSelection();
    if (event.inputType !== "deleteContentBackward" || !justReplaced || !isCollapsed) return;
    if (focusNode !== justReplaced.node || focusOffset !== justReplaced.offset) return; // con trỏ đã sang chỗ khác
    event.preventDefault();
    restoreTyped();
  }, { capture: true }); // trước khi group-editor.js xuống dòng

  // Chữ cuối tin chưa có dấu cách theo sau. Gửi bằng nút thì con trỏ có thể đang ở chỗ khác, nên tìm ở cuối ô.
  form.addEventListener("submit", () => {
    const last = editor.lastChild;
    const found = last?.nodeType === Node.TEXT_NODE && findEmoticon(last.data, last.data.length);
    if (!found) return;
    last.data = last.data.slice(0, -found.typed.length);
    last.after(found.picture.cloneNode());
    editor.dispatchEvent(new InputEvent("input"));
  }, { capture: true }); // trước khi HTMX đọc nội dung form
  form.addEventListener("message-sent", () => keptAsText.clear());
});
