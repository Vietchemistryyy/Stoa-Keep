// Ảnh gửi trong nhóm: chọn hoặc dán ảnh, xem trước, thu nhỏ trước khi gửi để đỡ tốn mạng và đỡ việc cho máy
// chủ. Máy chủ vẫn kiểm tra và mã hóa lại từ đầu. Không có JavaScript thì chỉ gửi được file tới 500 KB.
htmx.onLoad((content) => {
  const form = content.querySelector("#message-form");
  if (!form) return;
  const fileInput = document.getElementById("message-image");
  const preview = document.getElementById("image-preview");
  const message = document.getElementById("message-message");
  const sendButton = form.querySelector("[type=submit]");
  const largestFile = 500 * 1024; // bằng mức máy chủ nhận
  const longestSide = 1280; // bằng cạnh dài mà máy chủ lưu

  function describeSize(bytes) {
    const kilobytes = Math.ceil(bytes / 1024);
    return kilobytes > 1000 ? `${(kilobytes / 1024).toFixed(1).replace(".", ",")} MB` : `${kilobytes} KB`;
  }

  function setFile(file) {
    const files = new DataTransfer();
    files.items.add(file);
    fileInput.files = files.files;
  }

  function clearImage() {
    fileInput.value = "";
    preview.hidden = true;
    sendButton.disabled = false;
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

  // Thử nét trước, còn nặng thì giảm dần. Trình duyệt không ghi được WebP (Safari) thì dùng JPEG.
  async function shrink(picture) {
    const canvas = document.createElement("canvas");
    for (const [side, quality] of [[longestSide, 0.85], [longestSide, 0.65], [960, 0.65], [640, 0.6]]) {
      drawInto(canvas, picture, side);
      const encode = (type) => new Promise((resolve) => { canvas.toBlob(resolve, type, quality); });
      let smaller = await encode("image/webp");
      if (smaller?.type !== "image/webp") {
        const context = canvas.getContext("2d");
        context.globalCompositeOperation = "destination-over"; // JPEG không có nền trong suốt
        context.fillStyle = "white";
        context.fillRect(0, 0, canvas.width, canvas.height);
        smaller = await encode("image/jpeg");
      }
      if (smaller && smaller.size <= largestFile) return new File([smaller], "image", { type: smaller.type });
    }
    return null;
  }

  async function prepareImage() {
    const file = fileInput.files[0];
    showProblem("");
    if (!file) return clearImage();
    if (file.type === "image/gif" && file.size > largestFile) {
      clearImage();
      return showProblem(`GIF này nặng ${describeSize(file.size)}, tối đa 500 KB. Hãy chọn GIF nhẹ hơn`);
    }
    preview.hidden = true;
    sendButton.disabled = true; // chưa thu nhỏ xong mà gửi thì máy chủ từ chối ảnh gốc
    let picture;
    try {
      picture = await createImageBitmap(file);
    } catch (error) {
      if (fileInput.files[0] !== file) return;
      console.error("Không đọc được ảnh", error);
      clearImage();
      return showProblem("Không đọc được ảnh này. Hãy chọn ảnh JPEG, PNG, WebP hoặc GIF");
    }
    if (fileInput.files[0] !== file) return; // đã chọn ảnh khác hoặc đã gửi trong lúc chờ
    // GIF thu nhỏ trên canvas thì mất chuyển động
    const isSmall = Math.max(picture.width, picture.height) <= longestSide && file.size <= largestFile;
    const prepared = file.type === "image/gif" || isSmall ? file : await shrink(picture);
    if (fileInput.files[0] !== file) return;
    if (!prepared) {
      clearImage();
      return showProblem("Không thu nhỏ được ảnh này xuống 500 KB. Hãy chọn ảnh khác");
    }
    if (prepared !== file) setFile(prepared);
    drawInto(preview.querySelector("canvas"), picture, 320);
    preview.querySelector(".image-size").textContent = prepared === file
      ? describeSize(file.size)
      : `${describeSize(prepared.size)}, ảnh gốc ${describeSize(file.size)}`;
    preview.hidden = false;
    sendButton.disabled = false;
  }

  fileInput.addEventListener("change", prepareImage);
  form.addEventListener("message-sent", clearImage);
  preview.querySelector("button").addEventListener("click", () => {
    clearImage();
    fileInput.focus();
  });
  document.getElementById("message-editor").addEventListener("paste", (event) => {
    const image = [...event.clipboardData.files].find((file) => file.type.startsWith("image/"));
    // Dán từ Word hay Excel thì có cả chữ lẫn hình chụp của chữ đó: người dùng cần chữ
    if (!image || event.clipboardData.types.includes("text/plain")) return;
    event.preventDefault();
    setFile(image);
    prepareImage();
  });
});
