// Việc cần làm: HTMX lo việc gửi form và thay danh sách, ở đây chỉ thêm nút "Hoàn tác" sau khi bỏ một
// việc, giữ các phần đang mở không bị đóng lại khi danh sách được thay, và báo cho các mục trên trang
// tổng kết tải lại khi có việc thay đổi.
let openSections = [];

document.addEventListener("htmx:beforeSwap", () => {
  openSections = [...document.querySelectorAll("details[id][open]")].map((section) => section.id);
});

document.addEventListener("htmx:afterSwap", () => {
  for (const id of openSections) document.getElementById(id)?.setAttribute("open", "");
});

document.addEventListener("htmx:afterRequest", (event) => {
  const { requestConfig, successful, target } = event.detail;
  const form = requestConfig.elt; // detail.elt là phần tử nhận sự kiện: form đã bị thay nên không phải nó
  if (!successful || requestConfig.verb !== "post") return;
  const notice = document.querySelector("[data-notice]");
  notice.replaceChildren(); // thao tác mới xong thì lời mời hoàn tác của việc trước không còn đúng nữa
  if (form.closest("[data-refreshes-tasks]")) document.body.dispatchEvent(new CustomEvent("tasks-changed"));
  if (!form.dataset.cancelledMessage) return;
  showNotice(form.dataset.cancelledMessage, { undo: () => {
    // Vùng danh sách làm nguồn, để HTMX dùng lại đúng hx-target, hx-select đã khai báo ở đó
    htmx.ajax("POST", form.action, {
      source: document.getElementById(target.id),
      values: { status: form.dataset.undoStatus },
    });
  } });
  // Nút vừa bấm đã mất theo dòng, đưa con trỏ bàn phím tới "Hoàn tác"
  notice.querySelector("button").focus({ preventScroll: true });
});
