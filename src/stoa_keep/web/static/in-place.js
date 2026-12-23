// Sửa, xóa ngay trên trang đang xem. Máy chủ vẫn trả trang HTML đầy đủ như khi không có JavaScript;
// ở đây chỉ lấy phần cần dùng: [data-fragment] để mở tại chỗ, [data-live] để cập nhật số liệu.
// Có lỗi thì đi tới trang thường, nên không thao tác nào bị kẹt.
const postHeaders = { "X-CSRF-Token": document.querySelector('meta[name="csrf-token"]').content };

async function fetchPage(url, options) {
  const response = await fetch(url, options);
  if (response.redirected && new URL(response.url).pathname === "/login") {
    location.assign(response.url); // đã hết phiên đăng nhập
  }
  if (!response.ok) throw new Error(`Máy chủ trả về mã ${response.status}`);
  return new DOMParser().parseFromString(await response.text(), "text/html");
}

function addContent(parent, content) {
  parent.append(content);
  content.dispatchEvent(new CustomEvent("content-added", { bubbles: true }));
}

// Lấy lại số liệu mới. Vị trí cuộn giữ nguyên vì chỉ thay phần thay đổi.
async function refreshLiveRegions() {
  const knownRows = new Set([...document.querySelectorAll("[data-live] li[id]")].map((row) => row.id));
  const page = await fetchPage(location.href.split("#")[0]);
  for (const region of document.querySelectorAll("[data-live]")) {
    const update = document.adoptNode(page.getElementById(region.id));
    update.classList.add("is-refreshed"); // số liệu cập nhật thì biểu đồ không diễn lại từ đầu
    region.replaceWith(update);
    update.dispatchEvent(new CustomEvent("content-added", { bubbles: true }));
  }
  return [...document.querySelectorAll("[data-live] li[id]")].filter((row) => !knownRows.has(row.id));
}

function highlight(rows) {
  for (const row of rows) row.classList.add("is-new");
}

let noticeTimer;
function showNotice(text, undo) {
  const notice = document.querySelector("[data-notice]");
  const hideLater = () => {
    clearTimeout(noticeTimer);
    noticeTimer = setTimeout(() => notice.replaceChildren(), undo ? 10000 : 4000);
  };
  const message = document.createElement("span");
  message.textContent = text;
  notice.replaceChildren(message);
  if (undo) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = "Hoàn tác";
    button.addEventListener("click", undo);
    notice.append(button);
  }
  // Đang đưa chuột hoặc con trỏ vào thông báo thì chưa ẩn, để kịp bấm "Hoàn tác"
  notice.onpointerenter = notice.onfocusin = () => clearTimeout(noticeTimer);
  notice.onpointerleave = notice.onfocusout = hideLater;
  hideLater();
}

function closeRow() {
  const row = document.querySelector("li.has-form");
  if (!row) return;
  row.classList.remove("has-form");
  row.querySelector("[data-fragment]").remove();
  row.querySelector("[data-opens-in-row]").focus();
}

async function openInRow(link) {
  const page = await fetchPage(link.href);
  closeRow();
  const row = link.closest("li");
  row.classList.add("has-form");
  addContent(row, document.adoptNode(page.querySelector("[data-fragment]")));
  row.querySelector("[data-fragment] input").select();
  row.scrollIntoView({ block: "nearest" });
}

async function openDialog(link) {
  const page = await fetchPage(link.href);
  const dialog = document.createElement("dialog");
  dialog.setAttribute("aria-label", link.textContent);
  dialog.addEventListener("close", () => dialog.remove());
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close(); // bấm ra ngoài hộp thoại
  });
  document.querySelector(".page-body").append(dialog);
  addContent(dialog, document.adoptNode(page.querySelector("[data-fragment]")));
  dialog.showModal();
}

async function deleteWithUndo(link) {
  const deletedExpense = JSON.parse(link.dataset.undo);
  const message = link.dataset.deletedMessage;
  await fetchPage(link.href, { method: "POST", headers: postHeaders });
  await refreshLiveRegions();
  // Gửi lại nhiều lần cũng chỉ khôi phục một khoản, nên lỗi thì cho bấm lại
  const undo = async (event) => {
    event.target.disabled = true;
    try {
      await fetchPage("/expenses/restore", {
        method: "POST",
        headers: postHeaders,
        body: new URLSearchParams(deletedExpense),
      });
      highlight(await refreshLiveRegions());
      showNotice("Đã khôi phục khoản chi.");
    } catch (error) {
      console.error("Không hoàn tác được", error);
      showNotice("Chưa khôi phục được. Hãy thử lại.", undo);
    }
  };
  showNotice(message, undo);
  document.querySelector("[data-notice] button").focus(); // dòng vừa xóa đã mất, đưa con trỏ tới "Hoàn tác"
}

document.addEventListener("click", async (event) => {
  const link = event.target.closest("a");
  if (!link || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey) return;
  const dialog = link.closest("dialog");
  if (link.matches("[data-closes]") && (dialog || link.closest("li.has-form"))) {
    event.preventDefault();
    if (dialog) dialog.close();
    else closeRow();
    return;
  }
  const action = [["[data-opens-in-row]", openInRow], ["[data-opens-dialog]", openDialog], ["[data-undo]", deleteWithUndo]]
    .find(([selector]) => link.matches(selector))?.[1];
  if (!action) return;
  event.preventDefault();
  if (link.ariaBusy === "true") return;
  link.ariaBusy = "true";
  try {
    await action(link);
  } catch (error) {
    console.error("Không làm tại chỗ được, chuyển sang trang riêng", error);
    location.assign(link.href);
  } finally {
    link.ariaBusy = "false";
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !event.defaultPrevented && event.target.closest("li.has-form")) closeRow();
});

// form-messages.js báo form đã lưu xong
document.addEventListener("form-saved", async (event) => {
  const form = event.target;
  const { savedMessage, savesExpense } = form.dataset;
  const editedRow = form.closest("li");
  form.closest("dialog")?.close();
  if (!editedRow) form.reset();
  try {
    const newRows = await refreshLiveRegions();
    const row = editedRow ? document.getElementById(editedRow.id) : newRows[0];
    if (row) highlight([row]);
    if (editedRow) row?.querySelector("a, summary, button")?.focus({ preventScroll: true });
    else form.querySelector("input")?.focus({ preventScroll: true });
    showNotice(savesExpense !== undefined && !row ? `${savedMessage} Khoản này nằm ở tháng khác.` : savedMessage);
  } catch (error) {
    console.error("Đã lưu nhưng không lấy được số liệu mới, tải lại trang", error);
    location.reload();
  }
});

// Trên máy tính thì sẵn con trỏ ở ô số tiền; trên điện thoại sẽ làm bàn phím che mất trang
if (matchMedia("(hover: hover) and (min-width: 861px)").matches && !document.querySelector("[aria-invalid]")) {
  document.querySelector(".entry input")?.focus({ preventScroll: true });
}

// Thao tác qua HTMX mà không thành thì trang giữ nguyên, nên phải nói cho người dùng biết
document.addEventListener("htmx:afterRequest", (event) => {
  const { successful, xhr } = event.detail;
  if (successful || [400, 409].includes(xhr.status)) return;
  showNotice(xhr.status ? "Chưa làm được. Hãy tải lại trang rồi thử lại." : "Mất kết nối. Hãy thử lại.");
});

// Trên điện thoại hàng menu cuộn ngang: đưa mục đang xem vào tầm mắt
document.querySelector(".site-nav [aria-current]")?.scrollIntoView({ block: "nearest", inline: "center" });
