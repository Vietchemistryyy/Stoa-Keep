// Ô viết tin hiện emoji thành hình. Ô chữ thường (#message) vẫn là phần được gửi và luôn chứa cùng nội dung
// dạng `:tên:`. Không có JavaScript thì ô chữ thường được dùng trực tiếp.
//
// Các file group-*.js chạy lại mỗi khi có cuộc trò chuyện được đặt vào trang: lúc mở trang của nhóm, và mỗi
// lần khung chat nhỏ mở một nhóm.
let stopEditing = new AbortController();
htmx.onLoad((content) => {
  const editor = content.querySelector("#message-editor");
  if (!editor) return; // không có cuộc trò chuyện, hoặc đang xem lại các tin cũ
  stopEditing.abort(); // thôi nghe thay cho cuộc trò chuyện trước
  stopEditing = new AbortController();
  const field = document.getElementById("message");
  const pictures = new Map([...document.querySelectorAll("#emoji-picker [data-emoji] img")].map((picture) => [picture.alt, picture]));
  // Tên emoji chỉ có chữ, số, "-" và "_" nên ghép thẳng vào biểu thức được
  const codes = new RegExp(`(${[...pictures.keys()].join("|")})`);

  function textOf(node) {
    if (node.nodeType === Node.TEXT_NODE) return node.data.replaceAll("\u00a0", " ");
    if (node.nodeName === "IMG") return node.alt;
    if (node.nodeName === "BR") return "\n";
    const text = [...node.childNodes].map(textOf).join("");
    return node.nodeName === "DIV" && node !== editor && node.previousSibling ? `\n${text}` : text;
  }

  function contentFrom(text) {
    const content = document.createElement("div");
    for (const part of text.replaceAll("\r\n", "\n").split(codes)) {
      if (pictures.has(part)) content.append(pictures.get(part).cloneNode());
      else part.split("\n").forEach((line, index) => {
        if (index) content.append(document.createElement("br"));
        if (line) content.append(line);
      });
    }
    return content;
  }

  const show = (text) => editor.replaceChildren(...contentFrom(text).childNodes);

  editor.addEventListener("input", (event) => {
    field.value = textOf(editor);
    // Xóa hết chữ thì trình duyệt để lại một dòng trống, che mất lời gợi ý
    if (event.isComposing || !["", "\n"].includes(field.value)) return;
    field.value = "";
    editor.replaceChildren();
  });
  document.getElementById("message-form").addEventListener("message-sent", () => {
    if (textOf(editor) !== field.value) show(field.value);
  });

  // group-edits.js đổi cả nội dung ô viết khi bắt đầu hoặc thôi sửa một tin
  editor.addEventListener("text-replaced", (event) => {
    field.value = event.detail;
    show(field.value);
  });

  // Chỉ nhận chữ và emoji: không in đậm, không kéo thả, xuống dòng không tạo khối mới
  editor.addEventListener("beforeinput", (event) => {
    if (event.inputType === "insertParagraph") {
      event.preventDefault();
      document.execCommand("insertLineBreak");
    } else if (event.inputType.startsWith("format") || event.inputType === "insertFromDrop") {
      event.preventDefault();
    }
  });
  editor.addEventListener("paste", (event) => {
    event.preventDefault();
    const text = event.clipboardData.getData("text/plain");
    if (text) document.execCommand("insertHTML", false, contentFrom(text).innerHTML);
  });
  for (const name of ["copy", "cut"]) {
    editor.addEventListener(name, (event) => {
      event.preventDefault();
      event.clipboardData.setData("text/plain", textOf(getSelection().getRangeAt(0).cloneContents()));
      if (name === "cut") document.execCommand("delete");
    });
  }

  // Mở bảng emoji thì ô viết mất con trỏ, nên phải nhớ chỗ đang viết dở
  let writingPlace = null;
  document.addEventListener("selectionchange", () => {
    const selection = getSelection();
    if (document.activeElement === editor && selection.rangeCount && editor.contains(selection.getRangeAt(0).commonAncestorContainer)) {
      writingPlace = selection.getRangeAt(0).cloneRange();
    }
  }, { signal: stopEditing.signal });
  editor.addEventListener("emoji-chosen", (event) => {
    if (!writingPlace) {
      writingPlace = document.createRange();
      writingPlace.selectNodeContents(editor);
      writingPlace.collapse(false);
    }
    const picture = pictures.get(`:${event.detail.emoji}:`).cloneNode();
    writingPlace.deleteContents();
    writingPlace.insertNode(picture);
    writingPlace.setStartAfter(picture);
    writingPlace.collapse(true);
    if (event.detail.returnsToWriting) {
      const place = writingPlace.cloneRange();
      editor.focus();
      getSelection().removeAllRanges();
      getSelection().addRange(place);
    }
    picture.scrollIntoView({ block: "nearest" });
    editor.dispatchEvent(new InputEvent("input"));
  });

  show(field.value);
  field.hidden = true;
  editor.hidden = false;
});
