// Câu hỏi xóa mở ra tại chỗ (<details class="delete-task">): thêm nút "Thôi", và đóng lại khi bấm ra ngoài
// hoặc bấm Esc. Không có JavaScript thì bấm lại vào nút đã mở câu hỏi để đóng.
(() => {
  const openQuestions = () => document.querySelectorAll(".delete-task[open]");

  // Sự kiện toggle không nổi lên, nên phải nghe ở pha capture để nhận cả nội dung HTMX đặt vào sau
  document.addEventListener("toggle", (event) => {
    const question = event.target;
    if (!question.matches(".delete-task[open]")) return;
    let cancel = question.querySelector("[data-cancels]");
    if (!cancel) {
      cancel = document.createElement("button");
      cancel.type = "button";
      cancel.className = "pill";
      cancel.textContent = "Thôi";
      cancel.dataset.cancels = "";
      question.querySelector("form [type=submit]").after(cancel);
    }
    cancel.focus({ preventScroll: true });
    question.querySelector("form").scrollIntoView({ block: "nearest" });
  }, true);

  document.addEventListener("click", (event) => {
    const question = event.target.closest("[data-cancels]")?.closest(".delete-task");
    if (!question) return;
    question.open = false;
    question.querySelector("summary").focus();
  });

  document.addEventListener("pointerdown", (event) => {
    for (const question of openQuestions()) if (!question.contains(event.target)) question.open = false;
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    for (const question of openQuestions()) {
      const hadFocus = question.contains(document.activeElement);
      question.open = false;
      if (hadFocus) question.querySelector("summary").focus();
    }
  });
})();
