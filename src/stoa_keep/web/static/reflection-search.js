// Đọc một bài rồi bấm quay lại thì tìm lại đúng chữ cũ. Chữ cần tìm chỉ nằm trong lịch sử của tab này, không
// nằm trên đường dẫn (ADR-0023).
const searchForm = document.querySelector(".entry-search");
searchForm.addEventListener("submit", () => {
  history.replaceState({ ...history.state, reflectionQuery: searchForm.elements.query.value }, "");
});
// Đợi "load" để HTMX đã gắn vào form
window.addEventListener("load", () => {
  const query = history.state?.reflectionQuery;
  if (!query || searchForm.elements.query.value) return;
  searchForm.elements.query.value = query;
  searchForm.requestSubmit();
});
