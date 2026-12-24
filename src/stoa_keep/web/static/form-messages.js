// Gửi form mà không tải lại trang, rồi đặt thông báo của máy chủ ngay dưới từng ô. Nhờ vậy những gì
// đã gõ (kể cả mật khẩu) còn nguyên. Không có JavaScript thì form vẫn gửi như thường.
function showMessage(form, message, text) {
  message.textContent = text;
  message.hidden = !text;
  if (!message.id) return; // thông báo chung dưới nút, không gắn với ô nào
  const field = form.querySelector(`[aria-describedby~="${message.id}"]`);
  if (!field.matches("input, select, textarea")) return;
  if (text) field.setAttribute("aria-invalid", "true");
  else field.removeAttribute("aria-invalid");
}

// Lỗi chung của cả form: đặt dưới nút gửi, form không có chỗ đó thì hiện ở đáy màn hình
function showFormProblem(form, text) {
  const message = form.querySelector("[data-form-message]");
  if (message) showMessage(form, message, text);
  else showNotice(text, { isProblem: true });
}

function focusFirstProblem(form) {
  const message = form.querySelector(".field-message[id]:not([hidden])");
  const field = message && form.querySelector(`[aria-describedby~="${message.id}"]`);
  (field?.matches("fieldset") ? field.querySelector("input") : field)?.focus();
}

async function submitInPlace(form) {
  const fields = new FormData(form);
  const response = await fetch(form.action, {
    method: "POST",
    body: form.enctype === "multipart/form-data" ? fields : new URLSearchParams(fields), // có file thì phải là multipart
  });
  if (response.redirected) {
    // Trang có phần [data-live] thì ở lại, in-place.js cập nhật số liệu.
    const staysOnPage = form.matches("[data-in-place]") && document.querySelector("[data-live]");
    const { pathname } = new URL(response.url);
    // `data-saved-path`: chỉ tới đúng trang này mới là đã xong, tới trang khác thì trang đó tự giải thích
    const savedMessage = [undefined, pathname].includes(form.dataset.savedPath) && form.dataset.savedMessage;
    if (pathname === "/login") {
      goToLogin(response.url);
    } else if (form.matches("[data-reloads-page]")) {
      if (savedMessage) keepNotice(savedMessage);
      location.reload(); // cảnh nền của cả trang có thể đổi; tải lại thì vẫn giữ chỗ đang cuộn tới
    } else if (staysOnPage) {
      form.dispatchEvent(new CustomEvent("form-saved", { bubbles: true }));
    } else {
      if (savedMessage) keepNotice(savedMessage);
      location.assign(response.url);
    }
    return;
  }
  const page = new DOMParser().parseFromString(await response.text(), "text/html");
  const answers = [...page.querySelectorAll(".field-message:not([hidden])")];
  if (!answers.length) {
    showFormProblem(form, explainProblem(response.status));
    return;
  }
  for (const message of form.querySelectorAll(".field-message")) {
    const answer = answers.find((item) => item.id === message.id);
    showMessage(form, message, answer?.textContent ?? "");
  }
  focusFirstProblem(form);
}

// Tắt bong bóng nổi của trình duyệt, thông báo đã có chỗ dưới ô
function turnOffBrowserMessages(root) {
  for (const form of root.querySelectorAll("form[data-inline-messages]")) form.noValidate = true;
}

turnOffBrowserMessages(document);
document.addEventListener("content-added", (event) => turnOffBrowserMessages(event.target.parentElement));

// Nghe ở document để form được thêm vào trang sau này cũng dùng được
document.addEventListener("input", (event) => {
  const form = event.target.closest("form[data-inline-messages], [hx-boost] form");
  if (!form) return;
  const ids = event.target.closest("[aria-describedby]")?.getAttribute("aria-describedby") ?? "";
  const message = [...form.querySelectorAll(".field-message[id]")].find((item) => ids.split(" ").includes(item.id));
  if (!message) return;
  showMessage(form, message, "");
  // Trình duyệt lặng lẽ không nhận thêm chữ khi đã đủ `maxlength`, nên phải nói vì sao gõ không ra
  const { value, maxLength } = event.target;
  if (!(maxLength >= 10) || value.length < maxLength) return;
  message.textContent = `Đã đủ ${maxLength.toLocaleString("vi")} ký tự, ô này không nhận thêm.`;
  message.hidden = false;
});

document.addEventListener("reset", (event) => {
  for (const message of event.target.querySelectorAll(".field-message")) showMessage(event.target, message, "");
});

document.addEventListener("submit", async (event) => {
  const form = event.target;
  if (!form.matches("form[data-inline-messages]")) return;
  event.preventDefault();
  if (form.ariaBusy === "true") return;
  form.ariaBusy = "true";
  const stopWaiting = warnWhenSlow();
  try {
    await submitInPlace(form);
  } catch (error) {
    console.error("Không gửi được form", error);
    showFormProblem(form, explainProblem(0));
  } finally {
    stopWaiting();
    form.ariaBusy = "false";
  }
});
