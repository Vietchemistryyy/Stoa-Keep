// Trang tổng kết: mỗi mục tự tải nội dung. Mục nào lỗi thì chỉ mục đó hiện thông báo và nút "Thử lại".
for (const section of document.querySelectorAll(".review-section")) {
  const content = section.querySelector(".review-content");
  const problem = section.querySelector(".review-problem");
  const retryButton = problem.querySelector("button");

  content.addEventListener("htmx:afterRequest", (event) => {
    if (event.detail.requestConfig.elt !== content) return; // thao tác bên trong mục, không phải lần tải mục
    event.stopPropagation(); // lỗi đã hiện ngay trong mục, không cần thông báo chung của trang
    content.hidden = !event.detail.successful;
    problem.hidden = event.detail.successful;
    retryButton.disabled = false;
  });

  retryButton.addEventListener("click", () => {
    retryButton.disabled = true;
    htmx.trigger(content, "retry");
  });
}
