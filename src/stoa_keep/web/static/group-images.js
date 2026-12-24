// Ảnh gửi trong nhóm: chọn hoặc dán ảnh, xem trước, thu nhỏ trước khi gửi để đỡ tốn mạng và đỡ việc cho máy
// chủ. Máy chủ vẫn kiểm tra và mã hóa lại từ đầu. Không có JavaScript thì ảnh gốc được gửi thẳng.
(() => {
  const form = document.getElementById("message-form");
  if (!form) return;
  const fileInput = document.getElementById("image");
  const preview = document.getElementById("image-preview");
  const message = document.getElementById("message-message");
  const longestSide = 1280; // bằng cạnh dài mà máy chủ lưu

  function setFile(file) {
    const files = new DataTransfer();
    files.items.add(file);
    fileInput.files = files.files;
  }

  function clearImage() {
    fileInput.value = "";
    preview.hidden = true;
  }

  // Máy chủ thay cả dòng thông báo khi gửi lỗi, nên mỗi lần cần thì tìm lại
  function showProblem(text) {
    const line = document.getElementById("message-message") ?? message;
    line.textContent = text;
    line.hidden = !text;
  }

  function drawInto(canvas, picture, side) {
    const scale = Math.min(1, side / Math.max(picture.width, picture.height));
    canvas.width = Math.max(1, Math.round(picture.width * scale));
    canvas.height = Math.max(1, Math.round(picture.height * scale));
    const context = canvas.getContext("2d");
    context.imageSmoothingQuality = "high";
    context.drawImage(picture, 0, 0, canvas.width, canvas.height);
  }

  async function prepareImage() {
    const file = fileInput.files[0];
    showProblem("");
    if (!file) return clearImage();
    if (file.type === "image/gif" && file.size > 1024 * 1024) {
      clearImage();
      return showProblem("GIF nặng quá, tối đa 1 MB");
    }
    let picture;
    try {
      picture = await createImageBitmap(file);
    } catch (error) {
      console.error("Không đọc được ảnh", error);
      clearImage();
      return showProblem("Không đọc được ảnh này. Hãy chọn ảnh JPEG, PNG, WebP hoặc GIF");
    }
    if (fileInput.files[0] !== file) return; // đã chọn ảnh khác hoặc đã gửi trong lúc chờ
    drawInto(preview.querySelector("canvas"), picture, 320);
    preview.hidden = false;
    // GIF thu nhỏ trên canvas thì mất chuyển động
    const isSmall = Math.max(picture.width, picture.height) <= longestSide && file.size < 1024 * 1024;
    if (file.type === "image/gif" || isSmall) return;
    const canvas = document.createElement("canvas");
    drawInto(canvas, picture, longestSide);
    const smaller = await new Promise((resolve) => { canvas.toBlob(resolve, "image/webp", 0.9); });
    if (smaller && fileInput.files[0] === file) setFile(new File([smaller], "image", { type: smaller.type }));
  }

  fileInput.addEventListener("change", prepareImage);
  form.addEventListener("message-sent", clearImage);
  preview.querySelector("button").addEventListener("click", () => {
    clearImage();
    fileInput.focus();
  });
  document.getElementById("message").addEventListener("paste", (event) => {
    const image = [...event.clipboardData.files].find((file) => file.type.startsWith("image/"));
    // Dán từ Word hay Excel thì có cả chữ lẫn hình chụp của chữ đó: người dùng cần chữ
    if (!image || event.clipboardData.types.includes("text/plain")) return;
    event.preventDefault();
    setFile(image);
    prepareImage();
  });
})();
