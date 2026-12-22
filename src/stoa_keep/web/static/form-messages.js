// Gửi form mà không tải lại trang, rồi đặt thông báo của máy chủ ngay dưới từng ô. Nhờ vậy những gì
// đã gõ (kể cả mật khẩu) còn nguyên. Không có JavaScript thì form vẫn gửi như thường.
function showMessage(form, message, text) {
  message.textContent = text;
  message.hidden = !text;
  if (!message.id) return; // thông báo chung dưới nút, không gắn với ô nào
  const field = form.querySelector(`[aria-describedby~="${message.id}"]`);
  if (!field.matches("input")) return;
  if (text) field.setAttribute("aria-invalid", "true");
  else field.removeAttribute("aria-invalid");
}

function focusFirstProblem(form) {
  const message = form.querySelector(".field-message[id]:not([hidden])");
  const field = message && form.querySelector(`[aria-describedby~="${message.id}"]`);
  (field?.matches("fieldset") ? field.querySelector("input") : field)?.focus();
}

// Ngày gõ dở được trình duyệt gửi đi như ô trống, nên phải chặn ở đây chứ máy chủ không biết được
function hasUnreadableDate(form) {
  const field = [...form.elements].find((element) => element.validity?.badInput);
  if (!field) return false;
  showMessage(form, form.querySelector(`#${field.id}-message`), "Ngày chưa đủ hoặc không có thật.");
  field.focus();
  return true;
}

async function submitInPlace(form) {
  const response = await fetch(form.action, {
    method: "POST",
    body: new URLSearchParams(new FormData(form)),
  });
  if (response.redirected) {
    location.assign(response.url);
    return;
  }
  const page = new DOMParser().parseFromString(await response.text(), "text/html");
  const answers = [...page.querySelectorAll(".field-message:not([hidden])")];
  if (!answers.length) throw new Error(`Máy chủ trả về mã ${response.status}`);
  for (const message of form.querySelectorAll(".field-message")) {
    const answer = answers.find((item) => item.id === message.id);
    showMessage(form, message, answer?.textContent ?? "");
  }
  focusFirstProblem(form);
}

for (const form of document.querySelectorAll("form[data-inline-messages]")) {
  form.noValidate = true; // tắt bong bóng nổi của trình duyệt, thông báo đã có chỗ dưới ô
  form.addEventListener("input", (event) => {
    const ids = event.target.closest("[aria-describedby]")?.getAttribute("aria-describedby") ?? "";
    const message = [...form.querySelectorAll(".field-message[id]")].find((item) => ids.split(" ").includes(item.id));
    if (message) showMessage(form, message, "");
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (form.ariaBusy === "true" || hasUnreadableDate(form)) return;
    form.ariaBusy = "true";
    try {
      await submitInPlace(form);
    } catch (error) {
      console.error("Không gửi được form", error);
      showMessage(form, form.querySelector("[data-form-message]"), "Chưa gửi được. Hãy kiểm tra kết nối rồi thử lại.");
    } finally {
      form.ariaBusy = "false";
    }
  });
}
