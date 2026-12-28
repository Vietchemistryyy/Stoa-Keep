// Chọn nhiều tin của mình để xóa một lần. Bắt đầu từ mục "Chọn nhiều" của một tin; trong lúc chọn thì thanh chọn
// thay chỗ ô viết, và bấm vào đâu trên tin cũng là chọn hoặc bỏ chọn.
htmx.onLoad((content) => {
  const bar = content.querySelector("#selection-bar");
  if (!bar) return; // không có cuộc trò chuyện, hoặc đang xem lại các tin cũ
  const conversation = document.getElementById("conversation");
  const list = document.getElementById("message-list");
  const form = document.getElementById("selection-form");
  const question = bar.querySelector(".delete-task");
  const isSelecting = () => conversation.classList.contains("is-selecting");
  const chosenCount = () => list.querySelectorAll(".message-selector:checked").length;

  const showCount = () => {
    const count = chosenCount();
    bar.querySelector("strong").textContent = count ? `Đã chọn ${count} tin` : "Chưa chọn tin nào";
    question.hidden = !count;
    if (!count) question.open = false;
  };
  // Tin cũ hơn được tải thêm trong lúc chọn cũng cần ô chọn
  const addSelectors = () => {
    for (const message of list.querySelectorAll(".message.is-mine:not(.is-deleted, :has(> .message-selector))")) {
      const selector = document.createElement("input");
      selector.type = "checkbox";
      selector.className = "message-selector";
      selector.name = "message_ids";
      selector.value = message.id.replace("message-", "");
      selector.setAttribute("form", form.id);
      selector.setAttribute("aria-label", `Chọn tin: ${message.querySelector(".message-text").dataset.text || "Ảnh"}`);
      message.append(selector);
    }
  };
  const stopSelecting = () => {
    conversation.classList.remove("is-selecting");
    bar.hidden = true;
    question.open = false;
    for (const selector of list.querySelectorAll(".message-selector")) selector.remove();
  };

  list.addEventListener("click", (event) => {
    const start = event.target.closest("[data-selects-messages]");
    if (!start) return;
    addSelectors();
    const own = start.closest(".message").querySelector(".message-selector");
    own.checked = true;
    conversation.classList.add("is-selecting");
    bar.hidden = false;
    showCount();
    own.focus({ preventScroll: true });
  });
  // Pha capture: đang chọn thì bấm vào ảnh hay đường dẫn trong tin không được mở chúng
  list.addEventListener("click", (event) => {
    const message = event.target.closest(".message");
    if (!isSelecting() || !message || event.target.matches(".message-selector")) return;
    event.preventDefault();
    event.stopPropagation();
    message.querySelector(".message-selector")?.click();
  }, true);
  list.addEventListener("change", (event) => { if (event.target.matches(".message-selector")) showCount(); });
  conversation.addEventListener("htmx:afterSettle", () => {
    if (!isSelecting()) return;
    addSelectors();
    showCount(); // tin đang chọn có thể vừa bị xóa ở nơi khác
  });

  bar.querySelector("[data-stops-selecting]").addEventListener("click", stopSelecting);
  conversation.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !isSelecting() || question.open) return;
    event.stopPropagation();
    stopSelecting();
  });
  let sentCount = 0;
  form.addEventListener("htmx:beforeRequest", () => { sentCount = chosenCount(); });
  form.addEventListener("htmx:afterRequest", (event) => {
    if (!event.detail.successful) return;
    stopSelecting();
    showNotice(`Đã xóa ${sentCount} tin.`);
  });
});
