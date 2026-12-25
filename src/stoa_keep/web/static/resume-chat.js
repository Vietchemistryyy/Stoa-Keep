// Mở trang Chat trên màn rộng thì vào thẳng cuộc trò chuyện mở gần nhất, như Teams. Điện thoại dừng ở danh sách.
// Script không `defer` để chuyển trang trước khi màn đầu kịp hiện ra.
(() => {
  const { resumesChat } = document.currentScript.previousElementSibling.dataset;
  if (!resumesChat || !matchMedia("(min-width: 861px)").matches) return; // khớp với groups.css
  // Câu báo của trang trước, ví dụ "Bạn đã rời nhóm.", phải tới được trang sắp mở
  const notice = sessionStorage.getItem("notice");
  if (notice) addEventListener("pagehide", () => sessionStorage.setItem("notice", notice));
  location.replace(resumesChat);
})();
