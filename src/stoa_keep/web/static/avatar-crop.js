// Cắt ảnh đại diện trên trình duyệt: kéo để dịch, thanh trượt để phóng to. Chỉ phần đã cắt được gửi đi,
// nên ảnh gốc nặng bao nhiêu cũng lưu nhanh. Máy chủ vẫn kiểm tra và mã hóa lại từ đầu.
(() => {
  const form = document.querySelector("[data-avatar-form]");
  const canvas = form.querySelector("canvas");
  const context = canvas.getContext("2d");
  const fileInput = form.querySelector("[type=file]");
  const pickLabel = form.querySelector("[data-pick]");
  const zoom = form.querySelector("[data-zoom]");
  const saveButton = form.querySelector("button[type=submit]:not([form])");
  const cancelButton = form.querySelector("[data-cancel]");
  const removeButton = form.querySelector("[data-remove]");
  const message = form.querySelector(".field-message");
  const currentAvatar = document.querySelector("[data-current-avatar]");
  const pickText = pickLabel.textContent;
  let picture = null;
  let center = { x: 0, y: 0 }; // tâm vùng cắt, tính theo điểm ảnh của ảnh gốc

  // Cạnh của vùng cắt, tính theo điểm ảnh của ảnh gốc
  const cropSide = () => Math.min(picture.width, picture.height) / zoom.value;

  function draw() {
    const side = cropSide();
    const keepInside = (position, length) => Math.min(Math.max(position, side / 2), length - side / 2);
    center = { x: keepInside(center.x, picture.width), y: keepInside(center.y, picture.height) };
    context.fillStyle = "#f1ebdc"; // cùng màu máy chủ đặt sau ảnh trong suốt
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.imageSmoothingQuality = "high";
    context.drawImage(picture, center.x - side / 2, center.y - side / 2, side, side, 0, 0, canvas.width, canvas.height);
  }

  function moveBy(x, y) {
    center = { x: center.x + x, y: center.y + y };
    draw();
  }

  function showCropper(isCropping) {
    for (const part of [canvas, zoom.parentElement, saveButton, cancelButton]) part.hidden = !isCropping;
    currentAvatar.hidden = isCropping;
    if (removeButton) removeButton.hidden = isCropping;
    pickLabel.textContent = isCropping ? "Chọn ảnh khác" : pickText;
  }

  function stopCropping() {
    picture = null;
    form.reset();
    showCropper(false);
  }

  function showMessage(text) {
    message.textContent = text;
    message.hidden = !text;
  }

  fileInput.classList.add("visually-hidden");
  pickLabel.hidden = false;
  showCropper(false);

  fileInput.addEventListener("change", async () => {
    const file = fileInput.files[0];
    if (!file) return stopCropping();
    try {
      picture = await createImageBitmap(file);
    } catch (error) {
      console.error("Không đọc được ảnh", error);
      stopCropping();
      showMessage("Không đọc được ảnh này. Hãy chọn ảnh JPEG, PNG hoặc WebP.");
      return;
    }
    showMessage("");
    zoom.value = 1;
    center = { x: picture.width / 2, y: picture.height / 2 };
    draw();
    showCropper(true);
  });

  zoom.addEventListener("input", draw);
  cancelButton.addEventListener("click", () => {
    stopCropping();
    fileInput.focus();
  });

  let lastPoint = null;
  canvas.addEventListener("pointerdown", (event) => {
    canvas.setPointerCapture(event.pointerId);
    lastPoint = { x: event.clientX, y: event.clientY };
  });
  canvas.addEventListener("pointermove", (event) => {
    if (!lastPoint || !event.isPrimary) return;
    const scale = cropSide() / canvas.clientWidth;
    moveBy((lastPoint.x - event.clientX) * scale, (lastPoint.y - event.clientY) * scale);
    lastPoint = { x: event.clientX, y: event.clientY };
  });
  for (const eventName of ["pointerup", "pointercancel"]) {
    canvas.addEventListener(eventName, () => { lastPoint = null; });
  }
  canvas.addEventListener("keydown", (event) => {
    const [x, y] = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key] ?? [0, 0];
    if (!x && !y) return;
    event.preventDefault(); // không cuộn trang
    moveBy(x * cropSide() / 40, y * cropSide() / 40);
  });

  form.addEventListener("submit", (event) => {
    if (!picture || event.submitter !== saveButton) return;
    event.preventDefault();
    saveButton.disabled = true;
    canvas.toBlob((blob) => {
      const files = new DataTransfer();
      files.items.add(new File([blob], "avatar.jpg", { type: "image/jpeg" }));
      fileInput.files = files.files;
      form.submit();
    }, "image/jpeg", 0.92);
  });
  // Bấm Back về trang này thì bắt đầu lại từ ảnh đang dùng
  addEventListener("pageshow", (event) => {
    if (!event.persisted) return;
    saveButton.disabled = false;
    stopCropping();
  });
})();
