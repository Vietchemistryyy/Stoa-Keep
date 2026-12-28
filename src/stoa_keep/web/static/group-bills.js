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
    if (!content.childElementCount || dialog.open) return; // tải không được, hoặc bấm hai lần
    dialog.showModal();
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

  // Đọc số tiền như core/money.py với tiền đồng. NaN là chưa đọc được
  function readAmount(text) {
    const cleaned = text.replace(/\s/g, "").toLowerCase().replace(/(đ|₫|vnd)$/, "");
    if (!cleaned) return 0;
    const [, number, thousands] = cleaned.match(/^(\d[\d.,]*)(k?)$/) ?? [];
    if (!number) return NaN;
    const decimal = thousands && number.match(/^(\d+)[.,](\d{1,3})$/);
    if (decimal) return Number(decimal[1]) * 1000 + Number(decimal[2].padEnd(3, "0"));
    if (!/^\d+([.,]\d{3})*$/.test(number)) return NaN;
    return Number(number.replace(/[.,]/g, "")) * (thousands ? 1000 : 1);
  }

  const formatAmount = (amount) => `${amount.toLocaleString("vi-VN")} ₫`;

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
    preview.querySelector("[data-preview-payment]").textContent = `${form.elements.payer.selectedOptions[0].text} trả ngày ${form.elements.spent_on.value}${method === "even" ? `, chia đều ${entries.length} người` : ""}`;
    const lines = entries.map(({ name, share }) => previewLine(name, share === undefined ? "" : formatAmount(share)));
    if (difference) lines.push(previewLine("Tiền món " + formatAmount(paid + difference), `${difference > 0 ? "giảm" : "phụ thu"} ${formatAmount(Math.abs(difference))}`, "slip-note"));
    preview.querySelector("[data-preview-shares]").replaceChildren(...lines);
  }

  // Nói rõ app hiểu phần chênh là gì, vì gõ nhầm hay quên một người cũng tạo ra phần chênh
  function showDifference(form, typedCount, missing, difference) {
    const note = form.querySelector("[data-difference]");
    const sentences = [];
    if (typedCount && missing.length) sentences.push(`Chưa có tiền của ${missing.length > 3 ? `${missing.length} người` : missing.join(", ")} nên chưa tính.`);
    if (difference > 0) sentences.push(`Cộng lại nhiều hơn số đã trả ${formatAmount(difference)}. App coi là giảm giá, ai gọi món nhiều hơn thì được giảm nhiều hơn.`);
    if (difference < 0) sentences.push(`Cộng lại ít hơn số đã trả ${formatAmount(-difference)}. App coi là phụ thu như phí ship, ai gọi món nhiều hơn thì gánh nhiều hơn.`);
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
    amountField.placeholder = method !== "even" && partsTotal ? formatAmount(partsTotal) : "266.600 hoặc 266k";

    const counted = method === "even" ? joining : typed;
    let shares = [];
    if (paid && counted.length) shares = method === "even" ? splitEvenly(paid, counted.length) : splitByItems(paid, typed.map(({ part }) => part));
    counted.forEach((person, position) => { person.share = shares[position]; });

    for (const { shareNote, share, part } of everyone) shareNote.textContent = part && share !== undefined && share !== part ? `trả ${formatAmount(share)}` : "";

    const difference = method === "even" || !partsTotal ? 0 : partsTotal - paid;
    showPreview(form, method, paid, joining, difference);
    showDifference(form, method === "even" ? 0 : typed.length, joining.filter(({ part }) => !part).map(({ name }) => name), difference);
    form.querySelector("[data-bill-summary]").textContent = !joining.length ? "Chưa chọn ai"
      : method === "items" ? `${typed.length} trong ${joining.length} người đã có tiền`
        : `${joining.length} người${paid ? `, mỗi người ${paid % joining.length ? "khoảng " : ""}${formatAmount(shares[joining.length - 1])}` : " chia đều"}`;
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

  for (const name of ["input", "change"]) {
    document.addEventListener(name, (event) => {
      const form = event.target.closest("[data-bill-form]");
      if (form) showBill(form);
    });
  }
  htmx.onLoad((added) => {
    const form = added.matches("[data-bill-form]") ? added : added.querySelector("[data-bill-form]");
    if (form) showBill(form);
  });
})();
