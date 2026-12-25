// Bấm vào ảnh trong chat, ảnh nhóm hoặc ảnh đại diện của một người thì xem lớn ngay trên trang đang mở, đóng lại là về
// đúng chỗ đang đọc. Nghe ở document nên chạy được cả với tin tới sau và khung chat nhỏ. Ctrl+bấm vẫn mở thẻ mới như
// mọi đường dẫn.
document.addEventListener("click", (event) => {
  const link = event.target.closest("a[data-opens-photo]");
  if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  const viewer = document.createElement("dialog");
  viewer.className = "photo-viewer";
  viewer.setAttribute("aria-label", "Xem ảnh");
  const photo = link.querySelector("img").cloneNode();
  photo.removeAttribute("style"); // cỡ thu nhỏ trong khung tin nhắn
  photo.loading = "eager";
  photo.alt = link.dataset.opensPhoto;
  const closeButton = document.createElement("button");
  closeButton.type = "button";
  closeButton.textContent = "Đóng";
  viewer.append(closeButton, photo);
  viewer.addEventListener("click", ({ target }) => {
    if (target !== photo) viewer.close();
  });
  viewer.addEventListener("close", () => viewer.remove());
  // Ảnh trong thẻ cá nhân: khung xem nằm trong thẻ thì thẻ không tự đóng, xem xong vẫn còn đó
  (link.closest("[popover]") ?? document.body).append(viewer);
  viewer.showModal();
});
