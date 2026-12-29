// Cuộc trò chuyện của một nhóm, trên trang của nhóm hoặc trong khung chat nhỏ: hỏi máy chủ tin mới đều đặn, gửi bằng phím Enter, giữ chỗ đang đọc. HTMX lo việc gửi
// và thay nội dung. Không có JavaScript thì form vẫn gửi được, muốn thấy tin mới thì tải lại trang.
let stopFollowing = () => {};
htmx.onLoad((content) => {
  // Chat riêng đang bị chặn không có ô viết, nhưng vẫn mở ở tin mới nhất
  if (content.querySelector(".blocked-notice")) {
    const messages = document.querySelector(".message-scroll");
    messages.scrollTop = messages.scrollHeight;
  }
  const form = content.querySelector("#message-form");
  if (!form) return; // không có cuộc trò chuyện, hoặc đang xem lại các tin cũ
  stopFollowing(); // thôi hỏi tin của cuộc trò chuyện trước
  const conversation = document.getElementById("conversation");
  const isInWindow = form.closest("#chat-window") !== null;
  // Cửa sổ chat riêng mở để đó mà làm việc khác, nên chờ hai giờ mới dừng thay vì mười phút
  const pausesAfter = form.closest("[data-is-detached]") ? 120 : 10;
  const field = document.getElementById("message");
  const editor = document.getElementById("message-editor");
  const checker = document.getElementById("message-check");
  const pausedNotice = document.getElementById("updates-paused");
  const scroller = document.querySelector(".message-scroll");
  const messageList = document.getElementById("message-list");
  const jumpButton = document.getElementById("jump-to-latest");

  // Đang đọc tin cũ thì tin mới không kéo trang xuống
  let followsLatest = true;
  const scrollToLatest = () => { scroller.scrollTop = scroller.scrollHeight; };
  const distanceToLatest = () => scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight;
  const noteReadingPlace = () => {
    if (!scroller.clientHeight) return; // khung chat đang thu lại
    followsLatest = distanceToLatest() < 80;
    offerJump();
    offerMissed();
  };
  const showMessage = (message) => {
    followsLatest = false;
    message.scrollIntoView({ block: "center" });
    message.classList.remove("is-found");
    requestAnimationFrame(() => message.classList.add("is-found"));
  };

  // Mũi tên hiện khi đã kéo lên quá một màn hình, hoặc khi có tin của người khác vừa tới ở dưới chỗ đang đọc
  let messagesBelow = [];
  const offerJump = () => {
    const visibleBottom = scroller.scrollTop + scroller.clientHeight;
    messagesBelow = followsLatest ? [] : messagesBelow.filter((message) => message.isConnected && message.offsetTop >= visibleBottom);
    const newCount = messagesBelow.length;
    jumpButton.hidden = !newCount && distanceToLatest() <= scroller.clientHeight;
    jumpButton.classList.toggle("has-new-messages", newCount > 0);
    jumpButton.querySelector("span").textContent = newCount ? `${newCount} tin mới` : "Về tin mới nhất";
  };
  jumpButton.addEventListener("click", () => {
    if (messagesBelow.length) showMessage(messagesBelow[0]);
    else scrollToLatest();
    scroller.focus({ preventScroll: true }); // nút sắp ẩn, người dùng bàn phím vẫn ở trong cuộc trò chuyện
  });

  // Tin bị bỏ lỡ: tới lúc chưa mở cuộc trò chuyện, hoặc lúc trang bị ẩn, khung chat thu lại hay đang tạm dừng nhận
  // tin. Cuộc trò chuyện vẫn mở ở tin mới nhất; nút ở trên đưa tới tin bị bỏ lỡ đầu tiên và tự ẩn khi đã thấy tin đó.
  const missedButton = document.getElementById("jump-to-missed");
  let wasAway = false;
  let missed = null;
  const offerMissed = () => {
    const message = missed && document.getElementById(missed.id);
    if (message && !missed.isMarked) {
      messageList.querySelector(".missed-line")?.remove();
      const line = document.createElement("li");
      line.className = "missed-line";
      line.textContent = "Tin chưa đọc";
      message.before(line);
      missed.isMarked = true;
    }
    if (message && message.offsetTop >= scroller.scrollTop) missed = null;
    missedButton.hidden = !missed;
    if (missed) missedButton.querySelector("span").textContent = `${missed.count > 99 ? "99+" : missed.count} tin chưa đọc`;
  };
  missedButton.addEventListener("click", async () => {
    const { id } = missed;
    missedButton.disabled = true;
    // Bỏ lỡ nhiều hơn một trang thì tải lần lượt các trang cũ cho tới khi có tin đó
    while (!document.getElementById(id)) {
      const older = messageList.querySelector(".older-messages a");
      if (!older) break;
      await htmx.ajax("GET", older.getAttribute("hx-get"), { source: older, target: older.closest("li"), swap: "outerHTML" });
      if (older.isConnected) break; // tải không được, thông báo lỗi chung đã hiện; bấm lại thì thử tiếp
    }
    missedButton.disabled = false;
    const message = document.getElementById(id);
    if (!message || !form.isConnected) return;
    offerMissed();
    showMessage(message);
    messageList.querySelector(".missed-line").scrollIntoView({ block: "start" }); // các tin bị bỏ lỡ nằm từ đây trở xuống
    scroller.focus({ preventScroll: true });
  });

  scrollToLatest();
  if (missedButton.dataset.firstId) missed = { id: `message-${missedButton.dataset.firstId}`, count: Number(missedButton.dataset.count) };
  noteReadingPlace();
  // Mở lại khung chat, bàn phím điện thoại bật lên hay ô viết cao thêm thì tin mới nhất vẫn phải thấy
  scroller.addEventListener("scroll", noteReadingPlace, { passive: true });
  const heightWatcher = new ResizeObserver(() => { if (followsLatest) scrollToLatest(); });
  heightWatcher.observe(scroller);

  // Hỏi mỗi 4 giây khi trang đang được dùng, chậm lại sau 2 phút, dừng hẳn sau `pausesAfter` phút không ai
  // đụng tới và không có tin mới. Dừng thì máy chủ và database miễn phí mới được ngủ.
  let lastActivity = Date.now();
  let lastCheck = Date.now();

  const check = () => {
    lastCheck = Date.now();
    htmx.trigger(checker, "check-messages");
  };
  const timer = setInterval(() => {
    if (!form.isConnected) return stopFollowing();
    if (!scroller.clientHeight) { // khung chat đang thu lại: không hỏi, nên cũng không đánh dấu đã đọc
      wasAway = true;
      return;
    }
    const quietMinutes = (Date.now() - lastActivity) / 60000;
    pausedNotice.hidden = quietMinutes < pausesAfter;
    if (document.hidden || quietMinutes >= pausesAfter) return;
    if (Date.now() - lastCheck >= (quietMinutes < 2 ? 4000 : 20000)) check();
  }, 1000);

  const noteActivity = () => {
    if (!scroller.clientHeight) return;
    const wasPaused = !pausedNotice.hidden;
    lastActivity = Date.now();
    pausedNotice.hidden = true;
    if (!wasPaused) return;
    wasAway = true;
    check();
  };
  const listening = new AbortController();
  stopFollowing = () => {
    clearInterval(timer);
    heightWatcher.disconnect();
    listening.abort();
  };
  for (const name of ["pointerdown", "pointermove", "keydown", "scroll"]) {
    document.addEventListener(name, noteActivity, { passive: true, capture: true, signal: listening.signal });
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) wasAway = true;
    if (document.hidden || !scroller.clientHeight) return;
    noteActivity();
    check();
  }, { signal: listening.signal });

  // Mất mạng vài giây thì lần hỏi sau tự bù, nên không hiện thông báo lỗi chung. Còn 404 là không ở trong
  // nhóm nữa.
  checker.addEventListener("htmx:afterRequest", (event) => {
    event.stopPropagation();
    if (event.detail.successful) wasAway = false; // các tin bị bỏ lỡ, nếu có, vừa được thêm vào
    if (event.detail.xhr.status !== 404) return;
    if (isInWindow) document.getElementById("chat-window-back").click();
    else location.assign("/groups");
  });

  // Bấm một tin đã ghim, hay "Xem tin" ở dòng báo: tin đang có trên trang thì cuộn tới, không thì đường dẫn mở trang có tin đó
  conversation.addEventListener("click", (event) => {
    const link = event.target.closest("[data-shows-message]");
    const message = link && document.getElementById(link.dataset.showsMessage);
    if (!message) return;
    event.preventDefault();
    link.closest("details")?.removeAttribute("open");
    showMessage(message);
  });

  let knownMessages = new Set(); // các dòng đã có trước khi thay nội dung, để biết dòng nào vừa tới
  let openPeopleId = null; // danh sách người đã xem đang mở, được thay mới thì mở lại
  conversation.addEventListener("htmx:beforeSwap", () => {
    noteReadingPlace();
    knownMessages = new Set(messageList.children);
    openPeopleId = conversation.querySelector(".seen-people:popover-open")?.id;
  });
  conversation.addEventListener("htmx:afterSwap", (event) => {
    const people = openPeopleId && document.getElementById(openPeopleId);
    if (people && !people.matches(":popover-open")) people.showPopover();
    // Cảm xúc hay ảnh người đã xem hiện thêm một dòng dưới tin cuối cũng không được khuất
    if (event.detail.target.matches(".reactions, #seen-cursor") && followsLatest) scrollToLatest();
    if (event.detail.target.id !== "message-list") return;
    if (event.detail.requestConfig.elt === checker) lastActivity = Date.now();
    document.dispatchEvent(new Event("notifications-stale")); // vừa đọc tin mới, chuông phải bớt số ngay
    document.body.dispatchEvent(new Event("conversations-changed")); // tin cuối trong danh sách đã khác
    const newMessages = [...messageList.children].filter((line) => !knownMessages.has(line) && line.matches(".message:not(.is-mine, .is-deleted)"));
    if (followsLatest || (event.detail.requestConfig.elt === form && !form.dataset.edits)) {
      scrollToLatest();
      if (wasAway && newMessages.length) missed ??= { id: newMessages[0].id, count: newMessages.length };
      offerMissed();
    } else {
      messagesBelow.push(...newMessages);
    }
    knownMessages = new Set(messageList.children); // một phản hồi có thể gây ra nhiều lần afterSwap, mỗi tin chỉ đếm một lần
    offerJump();
  });

  let sentText = "";
  form.addEventListener("htmx:beforeRequest", () => { sentText = field.value; });
  form.addEventListener("htmx:afterRequest", (event) => {
    if (event.target !== form || !event.detail.successful) return;
    if (field.value === sentText) field.value = ""; // chưa gõ thêm gì trong lúc chờ gửi
    document.getElementById("message-message").hidden = true;
    form.dispatchEvent(new CustomEvent(form.dataset.edits ? "message-edited" : "message-sent"));
    editor.focus();
  });

  // Enter để gửi, Shift+Enter để xuống dòng. Bộ gõ tiếng Việt đang ghép chữ thì Enter là của bộ gõ; trên
  // điện thoại Enter luôn là xuống dòng.
  editor.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    if (matchMedia("(pointer: coarse)").matches) return;
    event.preventDefault();
    if (!form.querySelector("[type=submit]").disabled) form.requestSubmit();
  });
});

// Điện thoại: cuộc trò chuyện chiếm cả màn hình, bàn phím bật lên thì chỉ chiếm phần còn thấy được
const fullScreenChat = document.querySelector(".chat-page.has-conversation");
if (fullScreenChat) {
  const fitScreen = () => {
    if (visualViewport.scale > 1.01) return; // đang phóng to để đọc, khung giữ nguyên cỡ
    fullScreenChat.style.setProperty("--visible-top", `${visualViewport.offsetTop}px`);
    fullScreenChat.style.setProperty("--visible-height", `${visualViewport.height}px`);
  };
  visualViewport.addEventListener("resize", fitScreen);
  visualViewport.addEventListener("scroll", fitScreen);
  fitScreen();
}

// Nhiều tin liền nhau của một người, cách nhau dưới 5 phút, thì tin đầu có tên và tin cuối có ảnh đại diện. Mỗi
// ngày chỉ giữ một vạch. Tính lại mỗi khi danh sách đổi, vì tin tới từng lúc và tin ở giữa có thể bị xóa.
htmx.onLoad((content) => {
  const list = content.querySelector("#message-list");
  if (!list) return;
  const joinMessages = () => {
    let previous = null;
    let day = null;
    for (const message of list.children) {
      if (message.dataset.day) {
        message.hidden = message.dataset.day === day;
        day = message.dataset.day;
        if (message.hidden) continue;
      }
      const isContinued = previous?.dataset.author && previous.dataset.author === message.dataset.author
        && message.dataset.sentAt - previous.dataset.sentAt < 300;
      message.classList.toggle("is-continued", Boolean(isContinued));
      previous?.classList.toggle("is-followed", Boolean(isContinued));
      message.classList.remove("is-followed");
      previous = message;
    }
  };
  joinMessages();
  new MutationObserver(joinMessages).observe(list, { childList: true });
});

// Trạng thái hoạt động tự hỏi mỗi phút chứ không phải người dùng bấm, nên lỗi thì im lặng chờ lần sau.
document.addEventListener("htmx:afterRequest", (event) => {
  if (event.target.id === "presence-updates") event.stopPropagation();
}, true);
