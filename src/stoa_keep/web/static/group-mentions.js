// Gõ @ trong ô viết thì hiện gợi ý thành viên. Máy chủ tự tìm tên trong tin lúc gửi, nên ở đây chỉ chèn chữ.
// File này nạp trước group-chat.js để phím Enter chọn tên trước khi được hiểu là gửi tin.
htmx.onLoad((content) => {
  const list = content.querySelector("#mention-choices");
  const editor = content.querySelector("#message-editor");
  if (!list?.children.length || !editor) return; // chat riêng, hoặc đang xem lại các tin cũ
  const choices = [...list.children];
  const plain = (text) => text.toLowerCase().normalize("NFD").replaceAll("đ", "d").replace(/\p{M}/gu, "");
  let current = null; // tên đang được chọn trong danh sách

  // Phần "@la" ngay trước con trỏ
  function findQuery() {
    const { focusNode, focusOffset, isCollapsed } = getSelection();
    if (!isCollapsed || focusNode?.nodeType !== Node.TEXT_NODE || !editor.contains(focusNode)) return null;
    const match = focusNode.data.slice(0, focusOffset).match(/(?:^|[\s(])@([^@\n]{0,40})$/);
    return match && { node: focusNode, start: focusOffset - match[1].length - 1, end: focusOffset, text: plain(match[1]) };
  }

  function select(choice) {
    current = choice;
    for (const item of choices) item.setAttribute("aria-selected", item === choice);
    choice.scrollIntoView({ block: "nearest" });
    editor.setAttribute("aria-activedescendant", choice.id);
  }
  function close() {
    list.hidden = true;
    current = null;
    editor.removeAttribute("aria-activedescendant");
  }
  // Khớp đầu của tên hoặc của một chữ trong tên: "anh" cũng thấy "Lan Anh"
  function suggest() {
    const query = findQuery();
    const found = query && choices.filter((choice) => {
      choice.hidden = !` ${plain(choice.dataset.name)}`.includes(` ${query.text}`);
      return !choice.hidden;
    });
    if (!found?.length) return close();
    list.hidden = false;
    select(found.includes(current) ? current : found[0]);
  }
  function insert(choice) {
    const query = findQuery();
    close();
    if (!query) return;
    getSelection().setBaseAndExtent(query.node, query.start, query.node, query.end);
    document.execCommand("insertText", false, `@${choice.dataset.name}\u00a0`);
    close(); // chèn chữ lại mở gợi ý cho chính tên vừa chọn
  }

  // Tô tên trong ô viết mà không chèn thẻ nào vào chữ đang gõ
  const names = choices.map((choice) => choice.dataset.name).sort((first, second) => second.length - first.length);
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}_@])@(?:${names.map((name) => name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})(?![\\p{L}\\p{N}_])`, "giu");
  function highlight() {
    if (!CSS.highlights) return; // trình duyệt cũ: tên vẫn được nhắc, chỉ không đổi màu lúc gõ
    const found = new Highlight();
    const walker = document.createTreeWalker(editor, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      for (const match of walker.currentNode.data.replaceAll("\u00a0", " ").matchAll(pattern)) {
        const range = new Range();
        range.setStart(walker.currentNode, match.index);
        range.setEnd(walker.currentNode, match.index + match[0].length);
        found.add(range);
      }
    }
    CSS.highlights.set("mention", found);
  }

  editor.addEventListener("input", () => { suggest(); highlight(); });
  editor.addEventListener("click", suggest);
  editor.addEventListener("blur", close);
  document.getElementById("message-form").addEventListener("message-sent", close);
  editor.addEventListener("keydown", (event) => {
    if (list.hidden || event.isComposing) return;
    const shown = choices.filter((choice) => !choice.hidden);
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (step) select(shown.at((shown.indexOf(current) + step) % shown.length));
    else if (event.key === "Enter" || event.key === "Tab") insert(current);
    else if (event.key === "Escape") close();
    else return;
    event.preventDefault();
    event.stopImmediatePropagation(); // Enter không gửi tin, Esc không thu khung chat
  });
  list.addEventListener("mousedown", (event) => event.preventDefault()); // giữ con trỏ ở ô viết
  list.addEventListener("click", (event) => {
    const choice = event.target.closest("[role=option]");
    if (choice) insert(choice);
  });
});
