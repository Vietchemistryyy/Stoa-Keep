// Chép số tài khoản và lưu ảnh mã QR trong tấm trả tiền. Kết quả hiện ngay trên nút, vì khung báo chung của trang
// nằm dưới hộp thoại.
(() => {
  const showResult = (button, text) => {
    button.dataset.label ??= button.textContent;
    button.textContent = text;
    setTimeout(() => { button.textContent = button.dataset.label; }, 3000);
  };

  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-copies]");
    if (!button) return;
    try {
      await navigator.clipboard.writeText(button.dataset.copies);
      showResult(button, "Đã chép");
    } catch (error) {
      console.error("Không chép được số tài khoản", error);
      showResult(button, "Chưa chép được");
    }
  });

  // iPhone tải file về thì ảnh vào mục Tệp, app ngân hàng không thấy. Bảng chia sẻ mới có "Lưu hình ảnh"
  document.addEventListener("click", async (event) => {
    const link = event.target.closest("[data-saves-picture]");
    if (!link) return;
    const bytes = Uint8Array.from(atob(link.href.split(",")[1]), (letter) => letter.charCodeAt(0));
    const files = [new File([bytes], link.download, { type: "image/png" })];
    if (!navigator.canShare?.({ files })) return;
    event.preventDefault();
    try {
      await navigator.share({ files });
    } catch (error) {
      if (error.name === "AbortError") return; // người dùng tự đóng bảng chia sẻ
      console.error("Không lưu được ảnh QR", error);
      showResult(link, "Hãy nhấn giữ mã QR để lưu");
    }
  });
})();
