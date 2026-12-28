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

  function showSums(form, method, paid, partsTotal) {
    const sums = form.querySelector("[data-bill-sums]");
    sums.hidden = method === "even" || !partsTotal;
    if (sums.hidden) return;
    form.querySelector("[data-parts-label]").textContent = method === "items" ? "Cộng tiền món" : "Cộng các phần";
    form.querySelector("[data-parts-total]").textContent = formatAmount(partsTotal);
    const line = form.querySelector("[data-difference]");
    const difference = partsTotal - paid;
    line.hidden = !difference;
    const [less, more] = method === "items" ? ["Phụ thu", "Được giảm"] : ["Còn thiếu", "Đang thừa"];
    line.querySelector("dt").textContent = difference > 0 ? more : less;
    line.querySelector("dd").textContent = formatAmount(Math.abs(difference));
  }

  function showEvenShare(form, paid, count) {
    const amount = Math.floor(paid / count);
    form.querySelector("[data-even-share]").textContent = !count ? "Chưa chọn ai."
      : paid ? `${count} người, mỗi người ${paid % count ? "khoảng " : ""}${formatAmount(amount)}` : `${count} người chia đều`;
  }

  function showEveryoneToggle(form, joiningCount, everyoneCount) {
    const button = form.querySelector("[data-toggles-everyone]");
    button.hidden = false;
    button.textContent = joiningCount === everyoneCount ? "Bỏ chọn tất cả" : "Chọn tất cả";
  }

  function showShares(form) {
    const method = form.elements.split_method.value;
    const choices = [...form.querySelectorAll("[name=participants]")];
    const chosenIds = choices.filter((choice) => choice.checked).map((choice) => choice.value);
    const people = [...form.querySelectorAll(".bill-people > li")];
    for (const person of people) person.hidden = !chosenIds.includes(person.dataset.person);
    const joining = people.filter((person) => !person.hidden)
      .map((person) => ({ person, part: readAmount(person.querySelector(".bill-part").value) || 0 }));
    const partsTotal = joining.reduce((sum, { part }) => sum + part, 0);
    const amountField = form.elements.amount;
    // Để trống số tiền thì máy chủ lấy tổng các phần, nên chỗ trống cũng hiện số đó
    const paid = readAmount(amountField.value) || (method === "even" ? 0 : partsTotal);
    amountField.placeholder = method !== "even" && partsTotal ? formatAmount(partsTotal) : "266.600 hoặc 266k";
    const typed = joining.filter(({ part }) => part);
    const shares = method === "items" && paid && typed.length ? splitByItems(paid, typed.map(({ part }) => part)) : [];
    for (const entry of joining) {
      const share = shares[typed.indexOf(entry)];
      entry.person.querySelector("[data-share]").textContent = share === undefined ? "" : formatAmount(share);
    }
    const missing = joining.filter(({ part }) => !part).map(({ person }) => person.querySelector(".bill-person-name").textContent);
    const missingNote = form.querySelector("[data-missing-parts]");
    missingNote.hidden = method === "even" || !typed.length || !missing.length;
    missingNote.textContent = `Chưa nhập tiền nên chưa tính: ${missing.join(", ")}.`;
    showEvenShare(form, paid, chosenIds.length);
    showEveryoneToggle(form, chosenIds.length, choices.length);
    showSums(form, method, paid, partsTotal);
    form.querySelector("[data-payment-summary]").textContent = `${form.elements.payer.selectedOptions[0].text} trả, ngày ${form.elements.spent_on.value}`;
  }

  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-toggles-everyone]");
    if (!button) return;
    const choices = [...button.form.querySelectorAll("[name=participants]")];
    const isEveryoneChosen = choices.every((choice) => choice.checked);
    for (const choice of choices) choice.checked = !isEveryoneChosen;
    showShares(button.form);
  });

  for (const name of ["input", "change"]) {
    document.addEventListener(name, (event) => {
      const form = event.target.closest("[data-bill-form]");
      if (form) showShares(form);
    });
  }
  htmx.onLoad((added) => { for (const form of added.querySelectorAll("[data-bill-form]")) showShares(form); });
})();
