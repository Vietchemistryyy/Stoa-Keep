// Hóa đơn của nhóm: mở form và tấm trả tiền trong một hộp thoại ngay trên trang đang xem, và tính sẵn phần của
// từng người trong lúc gõ. Không có JavaScript thì các đường dẫn đó mở trang riêng, máy chủ tính khi lưu.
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

  // Nói rõ app hiểu phần chênh là gì, vì gõ nhầm hay quên một người cũng tạo ra phần chênh
  function showDifference(form, typedCount, missing, difference) {
    const note = form.querySelector("[data-difference]");
    const sentences = [];
    if (typedCount && missing.length) sentences.push(`Chưa tính ${missing.length > 3 ? `${missing.length} người` : missing.join(", ")} vì chưa có tiền.`);
    if (difference > 0) sentences.push(`Bạn trả ít hơn tổng các món ${formatAmount(difference)}, app coi là giảm giá và chia cho mọi người.`);
    if (difference < 0) sentences.push(`Bạn trả nhiều hơn tổng các món ${formatAmount(-difference)}, app coi là phụ phí và chia cho mọi người.`);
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
    showDifference(form, method === "even" ? 0 : typed.length, joining.filter(({ part }) => !part).map(({ name }) => name), difference);
    form.querySelector("[data-bill-summary]").textContent = !joining.length ? "Chưa chọn ai"
      : method === "items" ? (partsTotal ? `Tổng ${formatAmount(paid)}, ${typed.length} người` : "Nhập tiền của từng người")
        : paid ? `Mỗi người ${paid % joining.length ? "khoảng " : ""}${formatAmount(shares[joining.length - 1])}` : `Chia đều ${joining.length} người`;
    for (const name of form.querySelectorAll("[data-bill-name]")) name.setAttribute("aria-pressed", name.dataset.billName === form.elements.description.value.trim());
    const button = form.querySelector("[data-toggles-everyone]");
    if (!button) return;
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

  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-bill-name]");
    if (!button) return;
    button.form.elements.description.value = button.dataset.billName;
    showBill(button.form);
  });

  // 120000 hiện thành 120.000 ngay khi gõ. Đang gõ tắt như 120k, hay đang sửa ở giữa số, thì để nguyên
  function groupDigits(field) {
    if (field.selectionEnd !== field.value.length || !/^[\d.]+$/.test(field.value)) return;
    const digits = field.value.replace(/\D/g, "").slice(0, 10);
    field.value = Number(digits) ? Number(digits).toLocaleString("vi-VN") : digits;
  }

  for (const name of ["input", "change"]) {
    document.addEventListener(name, (event) => {
      const form = event.target.closest("[data-bill-form]");
      if (!form) return;
      if (event.type === "input" && event.target.matches(".bill-amount, .bill-part")) groupDigits(event.target);
      showBill(form);
    });
  }
  htmx.onLoad((added) => {
    const form = added.matches("[data-bill-form]") ? added : added.querySelector("[data-bill-form]");
    if (!form) return;
    form.querySelector(".bill-names").hidden = false;
    if (!form.elements.amount.value) form.elements.amount.focus();
    showBill(form);
  });
})();
