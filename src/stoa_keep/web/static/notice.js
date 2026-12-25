// Thông báo nhỏ ở đáy màn hình cho việc người dùng vừa làm, dùng chung cho mọi trang. Khi cuộc trò chuyện chiếm chỗ
// chính trên màn hình thì đáy là ô viết tin, nên câu báo hiện ở dải dưới tên cuộc trò chuyện (_chat_notices.html).
//
// - Form khai báo `data-saved-message="Đã lưu."`: form-messages.js (form thường) và phần HTMX ở cuối file này
//   tự hiện câu đó khi máy chủ báo đã làm xong.
// - Script gọi thẳng: `showNotice("Đã lưu.")`, thêm `{ undo }` để có nút "Hoàn tác", hoặc `{ isProblem: true }`
//   khi chưa làm được. Sắp chuyển trang thì gọi `keepNotice(...)`, trang sau sẽ hiện.
let noticeTimer;
let leavingNotice;

// Chạy hiệu ứng rồi gọi `whenDone`. Người dùng muốn ít chuyển động thì xong ngay.
function animateNotice(element, keyframes, whenDone) {
  const animation = element.animate(keyframes, { duration: wantsCalm() ? 0 : 200, easing: "ease-out" });
  animation.onfinish = whenDone;
  return animation;
}

// Trong cuộc trò chuyện: dải mở dần chiều cao để các tin trượt xuống. Nơi khác: nhích lên từ đáy.
function hiddenNoticeFrame(notice) {
  if (notice.dataset.notice === "chat") return { height: "0px", paddingBlock: "0px", opacity: 0 };
  return { translate: "0 1rem", opacity: 0 };
}

function hideNotice(notice) {
  if (!notice.hasChildNodes()) return;
  const shown = notice.dataset.notice === "chat" ? { height: `${notice.offsetHeight}px` } : {};
  leavingNotice = animateNotice(notice, [shown, hiddenNoticeFrame(notice)], () => notice.replaceChildren());
}

function showNotice(text, { undo, isProblem = false } = {}) {
  const pageNotice = document.querySelector('[data-notice=""]');
  const chatNotice = document.querySelector('[data-notice="chat"]');
  const notice = chatNotice?.checkVisibility() ? chatNotice : pageNotice;
  leavingNotice?.cancel(); // câu cũ đang ẩn dần thì không được xóa mất câu mới
  if (notice === chatNotice) pageNotice.replaceChildren();
  else chatNotice?.replaceChildren();
  const isAlreadyShown = notice.hasChildNodes();
  const hideLater = () => {
    clearTimeout(noticeTimer);
    if (isProblem) return; // lỗi thì ở lại tới khi người dùng đóng, để kịp đọc
    noticeTimer = setTimeout(() => hideNotice(notice), undo ? 10000 : 5000);
  };
  const addButton = (label, action) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.addEventListener("click", action);
    notice.append(button);
  };
  const message = document.createElement("span");
  message.textContent = text;
  if (isProblem) message.setAttribute("role", "alert");
  notice.classList.toggle("is-problem", isProblem);
  notice.classList.toggle("has-undo", Boolean(undo)); // vạch dưới đáy ngắn dần theo thời gian còn lại
  // Ngọn đèn nhỏ: sáng lên khi việc đã xong, tắt khi chưa xong
  const lamp = document.querySelector("[data-notice-lamp]").content.cloneNode(true);
  notice.replaceChildren(lamp, message);
  if (undo) addButton("Hoàn tác", undo);
  if (isProblem) addButton("Đóng", () => hideNotice(notice));
  if (!isAlreadyShown) {
    const shown = notice === chatNotice ? { height: `${notice.offsetHeight}px` } : {};
    animateNotice(notice, [hiddenNoticeFrame(notice), shown]);
  }
  // Đang đưa chuột hoặc con trỏ vào thông báo thì chưa ẩn, để kịp bấm "Hoàn tác"
  notice.onpointerenter = notice.onfocusin = () => clearTimeout(noticeTimer);
  notice.onpointerleave = notice.onfocusout = hideLater;
  hideLater();
}

// Giữ câu báo qua một lần chuyển trang. Trình duyệt chặn bộ nhớ thì chỉ mất câu báo, thao tác vẫn xong.
function keepNotice(text, options = {}) {
  try {
    sessionStorage.setItem("notice", JSON.stringify({ text, options }));
  } catch (error) {
    console.warn("Không giữ được thông báo cho trang sau", error);
  }
}

// Ctrl+Z hoàn tác việc vừa làm khi câu báo còn hiện. Đang gõ chữ thì Ctrl+Z vẫn là của ô đang gõ.
document.addEventListener("keydown", (event) => {
  if (event.key.toLowerCase() !== "z" || !(event.ctrlKey || event.metaKey) || event.shiftKey) return;
  if (event.target.closest("input, textarea, select, [contenteditable]")) return;
  const undoButton = document.querySelector("[data-notice].has-undo button:enabled");
  if (!undoButton) return;
  event.preventDefault();
  undoButton.click();
});

function showKeptNotice() {
  try {
    const kept = JSON.parse(sessionStorage.getItem("notice"));
    sessionStorage.removeItem("notice");
    if (kept) showNotice(kept.text, kept.options);
  } catch (error) {
    console.warn("Không đọc được thông báo của trang trước", error);
  }
}

// Vì sao chưa làm được, và làm gì tiếp. `status` là mã HTTP, 0 là không tới được máy chủ.
function explainProblem(status) {
  if (!status) return "Không kết nối được máy chủ. Hãy kiểm tra mạng rồi thử lại.";
  if (status === 403) return "Trang này đã mở quá lâu. Hãy tải lại trang rồi thử lại.";
  if (status === 404) return "Mục này không còn nữa, có thể vừa bị xóa ở nơi khác. Hãy tải lại trang.";
  if (status === 413) return "Nội dung gửi lên quá lớn, tối đa 10 MB.";
  if (status === 429) return "Bạn thao tác hơi nhanh. Hãy đợi một lát rồi thử lại.";
  if (status >= 500) return "Máy chủ đang gặp lỗi. Hãy thử lại sau ít phút.";
  return "Chưa làm được. Hãy tải lại trang rồi thử lại.";
}

function goToLogin(address) {
  keepNotice("Phiên đăng nhập đã hết. Đăng nhập lại rồi làm lại việc vừa rồi nhé.", { isProblem: true });
  location.assign(address);
}

showKeptNotice();

// Gửi đi rồi mà lâu chưa có trả lời thì nói là vẫn đang chờ. Trả về hàm để thôi đếm khi đã có trả lời.
function warnWhenSlow() {
  const timer = setTimeout(() => showNotice("Máy chủ trả lời hơi chậm, app vẫn đang chờ. Bạn chưa cần bấm lại."), 4000);
  return () => clearTimeout(timer);
}

document.addEventListener("htmx:beforeRequest", (event) => {
  if (event.detail.requestConfig.verb !== "get") event.detail.xhr.addEventListener("loadend", warnWhenSlow());
});

// Mất mạng thì báo suốt lúc đó, không đợi tới khi bấm lưu mới biết
function showConnection() {
  for (const connectionNotice of document.querySelectorAll("[data-connection-notice]")) {
    connectionNotice.textContent = navigator.onLine ? "" : "Mất kết nối mạng. Hãy giữ trang này mở, có mạng lại rồi lưu tiếp.";
  }
}
showConnection();
window.addEventListener("offline", showConnection);
window.addEventListener("online", () => {
  showConnection();
  showNotice("Đã có mạng trở lại.");
});

// Thao tác qua HTMX: trang giữ nguyên nên cả xong lẫn chưa xong đều phải nói. Mã 400 và 409 đã kèm lời giải
// thích hiện ngay trong trang.
document.addEventListener("htmx:afterRequest", (event) => {
  const { successful, xhr, requestConfig } = event.detail;
  if (!successful) {
    if (![400, 409].includes(xhr.status)) showNotice(explainProblem(xhr.status), { isProblem: true });
    return;
  }
  const { savedMessage } = requestConfig.elt.dataset;
  if (requestConfig.verb === "get" || !savedMessage || new URL(xhr.responseURL).pathname === "/login") return;
  showNotice(savedMessage);
});
