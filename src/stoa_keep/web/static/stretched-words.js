// Gõ kéo dài "ơiiiii" thì bộ gõ tiếng Việt thấy từ không có thật và trả lại phím đã gõ: "oiwiiiii". File này đặt
// lại chữ có dấu khi gõ xong từ. Backspace ngay sau đó lấy lại chữ của bộ gõ. File này nạp trước group-chat.js.
//
// Chỉ đặt lại khi ô viết đã thật sự hiện chữ có dấu, và các phím gõ ra chữ đó khớp hết với chữ bị trả lại. Nhờ
// vậy tiếng Anh gõ khi tắt bộ gõ, đường dẫn và chữ dán vào không bị đụng tới.
const accentKeys = {
  telex: { "\u0301": "s", "\u0300": "f", "\u0309": "r", "\u0303": "x", "\u0323": "j", "\u031b": "w", "\u0306": "w", "\u0335": "d" },
  vni: { "\u0301": "1", "\u0300": "2", "\u0309": "3", "\u0303": "4", "\u0323": "5", "\u0302": "6", "\u031b": "7", "\u0306": "8", "\u0335": "9" },
};

// Từ gốc của chữ đang hiện, đã bỏ phần kéo dài: "ơiii" thành "ơi"
function findStretchedRoot(shown, typed, last) {
  const baseOf = (letter) => letter.normalize("NFD")[0].toLowerCase();
  const root = [...shown.normalize("NFC")];
  while (root.length > 1 && root.at(-1).toLowerCase() === last && baseOf(root.at(-2)) === last) root.pop();
  if (baseOf(root.at(-1)) !== last) return null;
  // Telex hiểu "quasa" là "quấ", nên chữ cuối chỉ có mũ khi nó đã được gõ đôi từ trước, như "coosooo"
  if (/[aeo]/.test(last) && !/\d/.test(typed) && !/[\u0306\u031b]/.test(root.at(-1).normalize("NFD"))) {
    const isDoubled = typed.toLowerCase().replace(new RegExp(`${last}+$`), "").split(last).length > 2;
    const [letter, ...marks] = root.pop().normalize("NFD").replace("\u0302", "");
    root.push([letter, isDoubled ? "\u0302" : "", ...marks].join("").normalize("NFC"));
  }
  return root.join("");
}

// `shown` là chữ có dấu hiện ra gần nhất, `typed` là chữ bộ gõ trả lại. Không chắc thì trả về null.
function restoreStretchedWord(shown, typed) {
  if (!/^[a-z\d]*([a-z])\1$/i.test(typed)) return null;
  const last = typed.at(-1).toLowerCase();
  const root = findStretchedRoot(shown, typed, last);
  if (!root) return null;

  let marked = root.toLowerCase().normalize("NFD").replaceAll("đ", "d\u0335");
  const plain = marked.replace(/\p{M}/gu, "");
  // Phải có dấu và có dáng một âm tiết: gõ "Barnett" có lúc hiện "Bảnett", nhưng đó là tên riêng
  if (plain === marked || !/^[^aeiouy]*[aeiouy]{1,3}(?:c|ch|m|n|ng|nh|p|t)?$/.test(plain)) return null;

  let unused = typed.toLowerCase();
  const isVni = /\d/.test(typed);
  const keys = isVni ? accentKeys.vni : accentKeys.telex;
  if (unused.split(keys["\u031b"]).length === 2) marked = marked.replace("u\u031bo\u031b", "uo\u031b"); // "dduwocj" cũng là "được"
  if (/^[^w]+w/.test(unused) && !unused.includes("u")) marked = marked.replace("u\u031b", "\u031b"); // "nhwng" cũng là "nhưng"

  // Bỏ dần các phím cần để gõ ra từ gốc. Còn lại phải đúng là chữ cuối được gõ thêm.
  let previous = "";
  for (const letter of marked) {
    const key = letter === "\u0302" && !isVni ? previous : keys[letter] ?? letter;
    if (!unused.includes(key)) return null;
    unused = unused.replace(key, "");
    previous = letter;
  }
  return unused && unused === last.repeat(unused.length) ? root + typed.slice(-unused.length) : null;
}

htmx.onLoad((content) => {
  const editor = content.querySelector("#message-editor");
  if (!editor) return; // không có cuộc trò chuyện, hoặc đang xem lại các tin cũ
  let shown = null; // chữ có dấu hiện ra gần nhất của từ đang gõ
  let justRestored = null;

  // Từ nằm ngay trước con trỏ, có thể kèm ký tự vừa gõ để kết thúc từ
  function findWord() {
    const { focusNode, focusOffset, isCollapsed } = getSelection();
    if (!isCollapsed || focusNode?.nodeType !== Node.TEXT_NODE || !editor.contains(focusNode)) return null;
    const match = focusNode.data.slice(0, focusOffset).match(/(?<!\S)([\p{L}\p{M}\d]+)([^\p{L}\p{M}\d]?)$/u);
    return match && { node: focusNode, end: focusOffset, text: match[1], ending: match[2] };
  }

  function restoreBeforeCaret(word) {
    const restored = shown && restoreStretchedWord(shown, word.text);
    shown = null;
    if (!restored) return;
    // Thay qua lệnh soạn thảo để Ctrl+Z vẫn dùng được
    getSelection().setBaseAndExtent(word.node, word.end - word.text.length - word.ending.length, word.node, word.end);
    document.execCommand("insertText", false, restored + word.ending);
    const { focusNode, focusOffset } = getSelection();
    justRestored = { typed: word.text + word.ending, length: restored.length + word.ending.length, node: focusNode, offset: focusOffset };
  }

  function noteWord(isComposing) {
    const word = findWord();
    if (!word) return;
    if (!word.ending) shown = /[^\x00-\x7f]/.test(word.text) ? word.text : shown;
    else if (!isComposing) restoreBeforeCaret(word);
  }

  editor.addEventListener("input", (event) => {
    justRestored = null;
    // Bộ gõ xóa từng chữ rồi mới gõ lại, nên lúc xóa không được quên chữ đã hiện
    if (event.inputType?.startsWith("insert") && event.inputType !== "insertFromPaste") noteWord(event.isComposing);
  });
  editor.addEventListener("compositionend", () => noteWord(false));
  editor.addEventListener("beforeinput", (event) => {
    if (event.isComposing) return;
    if (["insertParagraph", "insertLineBreak"].includes(event.inputType)) {
      const word = findWord();
      if (word && !word.ending) restoreBeforeCaret(word);
      return;
    }
    const { focusNode, focusOffset, isCollapsed } = getSelection();
    if (event.inputType !== "deleteContentBackward" || !justRestored || !isCollapsed) return;
    if (focusNode !== justRestored.node || focusOffset !== justRestored.offset) return; // con trỏ đã sang chỗ khác
    event.preventDefault();
    getSelection().setBaseAndExtent(focusNode, focusOffset - justRestored.length, focusNode, focusOffset);
    document.execCommand("insertText", false, justRestored.typed);
  }, { capture: true }); // trước khi group-editor.js xuống dòng

  // Chữ cuối tin chưa có dấu cách theo sau. Gửi bằng nút thì con trỏ có thể đang ở chỗ khác, nên tìm ở cuối ô.
  document.getElementById("message-form").addEventListener("submit", () => {
    const last = editor.lastChild;
    const typed = last?.nodeType === Node.TEXT_NODE && last.data.match(/(?<!\S)[a-z\d]+$/i)?.[0];
    const restored = shown && typed && restoreStretchedWord(shown, typed);
    shown = null;
    if (!restored) return;
    last.data = last.data.slice(0, -typed.length) + restored;
    editor.dispatchEvent(new InputEvent("input"));
  }, { capture: true }); // trước khi HTMX đọc nội dung form
});
