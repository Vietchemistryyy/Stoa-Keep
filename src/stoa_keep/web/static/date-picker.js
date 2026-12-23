// Lịch chọn ngày bằng tiếng Việt cho ô ngày/tháng/năm, tuần bắt đầu từ thứ Hai. Không có JavaScript
// thì vẫn gõ ngày vào ô được, chỉ không có nút mở lịch.
function formatDay(day) {
  const twoDigits = (number) => String(number).padStart(2, "0");
  return `${twoDigits(day.getDate())}/${twoDigits(day.getMonth() + 1)}/${day.getFullYear()}`;
}

function readDay(text) {
  const parts = text.trim().match(/^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$/);
  if (!parts) return null;
  const day = new Date(Number(parts[3]), Number(parts[2]) - 1, Number(parts[1]));
  return day.getDate() === Number(parts[1]) ? day : null;
}

function addDays(day, count) {
  return new Date(day.getFullYear(), day.getMonth(), day.getDate() + count);
}

function createButton(text, label, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = text;
  if (label) button.setAttribute("aria-label", label);
  button.addEventListener("click", onClick);
  return button;
}

function setUpDatePicker(container) {
  const input = container.querySelector("input");
  const toggle = container.querySelector(".date-toggle");
  const today = readDay(container.dataset.today);
  const calendar = document.createElement("div");
  let focusedDay = today;
  calendar.className = "calendar";
  calendar.hidden = true;
  calendar.setAttribute("role", "dialog");
  calendar.setAttribute("aria-label", "Chọn ngày");
  container.append(calendar);

  function close() {
    calendar.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
  }

  function choose(day) {
    input.value = formatDay(day);
    input.dispatchEvent(new Event("input", { bubbles: true })); // để thông báo lỗi cũ biến mất
    close();
    toggle.focus();
  }

  function show(day, movesFocus) {
    focusedDay = day;
    const header = document.createElement("div");
    header.className = "calendar-header";
    const title = document.createElement("strong");
    title.setAttribute("aria-live", "polite");
    title.textContent = `Tháng ${day.getMonth() + 1}/${day.getFullYear()}`;
    const showMonth = (offset) => show(new Date(day.getFullYear(), day.getMonth() + offset, 1), false);
    header.append(
      createButton("\u2190", "Tháng trước", () => showMonth(-1)),
      title,
      createButton("\u2192", "Tháng sau", () => showMonth(1)),
    );

    const grid = document.createElement("div");
    grid.className = "calendar-grid";
    for (const name of ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]) {
      const heading = document.createElement("span");
      heading.textContent = name;
      heading.setAttribute("aria-hidden", "true");
      grid.append(heading);
    }
    const selected = readDay(input.value);
    const dayCount = new Date(day.getFullYear(), day.getMonth() + 1, 0).getDate();
    for (let number = 1; number <= dayCount; number += 1) {
      const current = new Date(day.getFullYear(), day.getMonth(), number);
      const button = createButton(String(number), formatDay(current), () => choose(current));
      if (number === 1) button.style.gridColumnStart = ((current.getDay() + 6) % 7) + 1;
      if (formatDay(current) === formatDay(today)) button.classList.add("is-today");
      button.setAttribute("aria-pressed", String(selected !== null && formatDay(current) === formatDay(selected)));
      button.tabIndex = number === day.getDate() ? 0 : -1;
      grid.append(button);
    }

    const shortcuts = document.createElement("div");
    shortcuts.className = "calendar-shortcuts";
    shortcuts.append(
      createButton("Hôm nay", "", () => choose(today)),
      createButton("Hôm qua", "", () => choose(addDays(today, -1))),
    );
    calendar.replaceChildren(header, grid, shortcuts);
    if (movesFocus) grid.querySelector('[tabindex="0"]').focus();
  }

  toggle.hidden = false;
  toggle.addEventListener("click", () => {
    if (!calendar.hidden) {
      close();
      return;
    }
    calendar.hidden = false;
    toggle.setAttribute("aria-expanded", "true");
    show(readDay(input.value) ?? today, true);
    calendar.scrollIntoView({ block: "nearest" });
  });
  calendar.addEventListener("keydown", (event) => {
    const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[event.key];
    if (step && event.target.closest(".calendar-grid")) {
      event.preventDefault();
      show(addDays(focusedDay, step), true);
    }
  });
  container.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || calendar.hidden) return;
    event.preventDefault(); // chỉ đóng lịch, không đóng luôn form đang chứa nó
    close();
    toggle.focus();
  });
  document.addEventListener("pointerdown", (event) => {
    if (!container.contains(event.target)) close();
  });
  // Bàn phím số trên điện thoại không có dấu gạch chéo nên tự thêm sau ngày và tháng
  input.addEventListener("input", (event) => {
    if (event.inputType === "insertText" && /^\d{2}(\/\d{2})?$/.test(input.value)) input.value += "/";
  });
}

for (const container of document.querySelectorAll("[data-date-picker]")) setUpDatePicker(container);
document.addEventListener("content-added", (event) => {
  for (const container of event.target.querySelectorAll("[data-date-picker]")) setUpDatePicker(container);
});
