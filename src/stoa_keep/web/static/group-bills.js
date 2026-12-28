// Hóa đơn của nhóm: mở form và tấm trả tiền trong một hộp thoại ngay trên trang đang xem, và tính sẵn phần của
// từng người, vẽ sẵn tờ hóa đơn trong lúc gõ. Không có JavaScript thì các đường dẫn đó mở trang riêng, máy chủ tính khi lưu.
(() => {
  const { datePickerAddress } = document.currentScript.dataset;
  const dialog = document.createElement("dialog");
  dialog.id = "slip-dialog";
  dialog.className = "slip-dialog";
  dialog.setAttribute("aria-label", "Hóa đơn của nhóm");
  const content = document.createElement("div");
  content.id = "slip-dialog-content";
  dialog.append(content);
  document.body.append(dialog);

  document.addEventListener("click", async (event) => {
    if (event.target === dialog || event.target.closest("[data-closes-slip]")) return dialog.close();
    const link = event.target.closest("[data-opens-slip]");
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    content.replaceChildren();
    await htmx.ajax("GET", link.href, { target: content, swap: "innerHTML" });
  });
  // Mở khi có nội dung mới, kể cả khi một nút ngoài hộp thoại bị từ chối vì số nợ vừa đổi
  document.body.addEventListener("htmx:afterSwap", (event) => {
    if (event.detail.target !== content || !content.childElementCount) return;
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    // Trang chat không nạp sẵn lịch chọn ngày. Nạp xong thì nó tự gắn vào form đang mở
    if (content.querySelector("[data-date-picker]") && typeof setUpDatePicker === "undefined") {
      const script = document.createElement("script");
      script.src = datePickerAddress;
      document.head.append(script);
    }
  });
  document.body.addEventListener("expense-recorded", () => dialog.close());
  // Lịch chọn ngày đang mở thì Esc chỉ đóng lịch
  dialog.addEventListener("cancel", (event) => { if (content.querySelector(".calendar:not([hidden])")) event.preventDefault(); });

  // ---------- Tính sẵn phần của từng người, cùng cách với bills.py ----------

  const formatAmount = (amount) => `${amount.toLocaleString("vi-VN")}\u00a0₫`;

  function splitEvenly(amount, count) {
    return Array.from({ length: count }, (_, position) => Math.floor(amount / count) + (position < amount % count ? 1 : 0));
  }

  // BigInt vì tiền nhân với tiền món vượt quá số nguyên chính xác của JavaScript
  function splitByItems(amount, items) {
    const total = items.reduce((sum, item) => sum + BigInt(item), 0n);
    const parts = items.map((item, position) => {
      const product = BigInt(amount) * BigInt(item);
      return { position, share: Number(product / total), remainder: product % total };
    });
    const missing = amount - parts.reduce((sum, part) => sum + part.share, 0);
    const byRemainder = [...parts].sort((one, other) => (one.remainder < other.remainder ? 1 : one.remainder > other.remainder ? -1 : 0));
    for (const part of byRemainder.slice(0, missing)) part.share += 1;
    return parts.map((part) => part.share);
  }

  // Một dòng của tờ hóa đơn, cùng dạng với _bill.html
  function previewLine(name, amount, className = "") {
    const line = document.createElement("li");
    line.className = `slip-line ${className}`;
    const [about, dots, sum] = [name, "", amount].map((text) => Object.assign(document.createElement("span"), { textContent: text }));
    dots.className = "slip-dots";
    sum.className = "slip-amount";
    line.append(about, dots, sum);
    return line;
  }

  function showPreview(form, method, paid, entries, difference) {
    const preview = form.querySelector("[data-bill-preview]");
    preview.hidden = false;
    const description = form.elements.description.value.trim();
    preview.classList.toggle("is-blank", !description && !paid);
    preview.querySelector("[data-preview-description]").textContent = description || "Hóa đơn";
    preview.querySelector("[data-preview-amount]").textContent = formatAmount(paid);
    preview.querySelector("[data-preview-payment]").textContent = `Bạn trả trước ngày ${form.elements.spent_on.value}${method === "even" ? `, chia đều ${entries.length} người` : ""}`;
    const lines = entries.map(({ name, share }) => previewLine(name, share === undefined ? "" : formatAmount(share)));
    if (difference) lines.push(previewLine("Tiền món " + formatAmount(paid + difference), `${difference > 0 ? "giảm" : "cộng thêm"} ${formatAmount(Math.abs(difference))}`, "slip-note"));
    preview.querySelector("[data-preview-shares]").replaceChildren(...lines);
  }

  // Nói rõ app hiểu phần chênh là gì, vì gõ nhầm hay quên một người cũng tạo ra phần chênh
  function showDifference(form, typedCount, missing, difference) {
    const note = form.querySelector("[data-difference]");
    const sentences = [];
    if (typedCount && missing.length) sentences.push(`Chưa có tiền của ${missing.length > 3 ? `${missing.length} người` : missing.join(", ")} nên chưa tính.`);
    if (difference > 0) sentences.push(`Tiền món nhiều hơn số bạn đã trả ${formatAmount(difference)}. App coi đó là giảm giá, ai gọi nhiều được giảm nhiều.`);
    if (difference < 0) sentences.push(`Tiền món ít hơn số bạn đã trả ${formatAmount(-difference)}. App coi đó là phí ship hay phụ phí, ai gọi nhiều trả thêm nhiều.`);
    note.hidden = !sentences.length;
    note.textContent = sentences.join(" ");
  }

  function showBill(form) {
    const method = form.elements.split_method.value;
    const everyone = [...form.querySelectorAll(".bill-people > li")].map((person) => ({
      shareNote: person.querySelector("[data-share]"),
      isJoining: person.querySelector("[name=participants]").checked,
      name: person.querySelector(".bill-person-name").textContent,
      part: readAmount(person.querySelector(".bill-part").value) || 0,
    }));
    const joining = everyone.filter((person) => person.isJoining);
    const typed = joining.filter((person) => person.part);
    const partsTotal = typed.reduce((sum, { part }) => sum + part, 0);
    const amountField = form.elements.amount;
    // Để trống số tiền thì máy chủ lấy tổng các phần, nên chỗ trống cũng hiện số đó
    const paid = readAmount(amountField.value) || (method === "even" ? 0 : partsTotal);
    amountField.placeholder = method !== "even" && partsTotal ? partsTotal.toLocaleString("vi-VN") : "0";

    const counted = method === "even" ? joining : typed;
    let shares = [];
    if (paid && counted.length) shares = method === "even" ? splitEvenly(paid, counted.length) : splitByItems(paid, typed.map(({ part }) => part));
    counted.forEach((person, position) => { person.share = shares[position]; });

    for (const { shareNote, share, part } of everyone) shareNote.textContent = part && share !== undefined && share !== part ? `trả ${formatAmount(share)}` : "";

    const difference = method === "even" || !partsTotal ? 0 : partsTotal - paid;
    showPreview(form, method, paid, typed.length && method !== "even" ? typed : joining, difference);
    showDifference(form, method === "even" ? 0 : typed.length, joining.filter(({ part }) => !part).map(({ name }) => name), difference);
    form.querySelector("[data-bill-summary]").textContent = !joining.length ? "Bấm vào ai để thêm người đó."
      : method === "items" ? `${typed.length} trong ${joining.length} người đã có tiền`
        : `${joining.length} người${paid ? `, mỗi người ${paid % joining.length ? "khoảng " : ""}${formatAmount(shares[joining.length - 1])}` : ""}`;
    // Câu nào trả lời xong thì số thứ tự thành dấu đã xong
    const isPaymentKnown = Boolean(form.elements.description.value.trim() && paid);
    const isDone = [isPaymentKnown, isPaymentKnown && (method === "even" ? joining.length : typed.length)];
    isDone.forEach((done, position) => form.querySelector(`[data-bill-step="${position + 1}"]`).classList.toggle("is-done", Boolean(done)));
    for (const name of form.querySelectorAll("[data-bill-name]")) name.setAttribute("aria-pressed", name.dataset.billName === form.elements.description.value.trim());
    showStep(form);
    const button = form.querySelector("[data-toggles-everyone]");
    button.hidden = false;
    button.textContent = joining.length === everyone.length ? "Bỏ chọn tất cả" : "Chọn tất cả";
  }

  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-toggles-everyone]");
    if (!button) return;
    const choices = [...button.form.querySelectorAll("[name=participants]")];
    const isEveryoneChosen = choices.every((choice) => choice.checked);
    for (const choice of choices) choice.checked = !isEveryoneChosen;
    showBill(button.form);
  });

  // ---------- Từng câu hỏi một trên điện thoại, và bàn phím số ----------

  function showStep(form) {
    const step = Number(form.dataset.step);
    const [back, next] = form.querySelectorAll("[data-moves-step]");
    back.hidden = step === 1;
    next.hidden = step === 3;
    next.textContent = step === 1 && !form.elements.amount.value.trim() ? "Tiếp, nhập tiền từng người" : "Tiếp";
  }

  function moveStep(form, direction) {
    const step = Number(form.dataset.step);
    const { description, amount, split_method: method } = form.elements;
    if (step === 1 && direction > 0) {
      description.setCustomValidity(description.value.trim() ? "" : "Đặt tên cho hóa đơn, ví dụ Cơm trưa");
      if (!description.reportValidity()) return;
      if (!amount.value.trim()) method.value = "items"; // chưa biết tổng thì cộng từ tiền của từng người
    }
    form.dataset.step = step + direction;
    showBill(form);
    const title = form.querySelector(`[data-bill-step="${form.dataset.step}"] h3`);
    title.tabIndex = -1;
    title.focus();
  }

  function pressKey(field, key) {
    // Đang gõ tắt như 266k thì chỉ nối chữ, còn lại thì tự thêm dấu chấm hàng nghìn
    const isShorthand = /[^\d.\s]/.test(field.value);
    const text = key ? field.value + key : field.value.slice(0, -1);
    const digits = text.replace(/\D/g, "").slice(0, 10);
    field.value = isShorthand ? text : digits && Number(digits) ? Number(digits).toLocaleString("vi-VN") : "";
  }

  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-moves-step], [data-bill-key], [data-bill-name]");
    if (!button) return;
    const { form } = button;
    if (button.matches("[data-moves-step]")) return moveStep(form, Number(button.dataset.movesStep));
    if (button.matches("[data-bill-key]")) pressKey(form.elements.amount, button.dataset.billKey);
    else form.elements.description.value = button.dataset.billName;
    form.elements.description.setCustomValidity("");
    showBill(form);
  });
  // Điện thoại: Enter ở câu đầu thì sang câu sau, không gửi hóa đơn còn dở
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.isComposing || !event.target.matches(".bill-form input")) return;
    const { form } = event.target;
    if (form.dataset.step === "3" || !form.querySelector("[data-moves-step='1']").checkVisibility()) return;
    event.preventDefault();
    moveStep(form, 1);
  });

  for (const name of ["input", "change"]) {
    document.addEventListener(name, (event) => {
      const form = event.target.closest("[data-bill-form]");
      if (!form) return;
      form.elements.description.setCustomValidity("");
      showBill(form);
    });
  }
  htmx.onLoad((added) => {
    const form = added.matches("[data-bill-form]") ? added : added.querySelector("[data-bill-form]");
    if (!form) return;
    form.classList.add("is-stepped");
    for (const extra of form.querySelectorAll(".bill-names, .bill-keys")) extra.hidden = false;
    // Màn chạm đã có bàn phím số trong form, không cần thêm bàn phím của máy che mất
    if (matchMedia("(pointer: coarse)").matches) form.elements.amount.inputMode = "none";
    else if (!form.elements.amount.value) form.elements.amount.focus();
    showBill(form);
  });
})();
