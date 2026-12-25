// Bảng chọn emoji: thả vào một tin, hoặc chèn vào ô viết. Bảng ở yên để chọn nhiều cái liền nhau.
// Không có JavaScript thì vẫn bấm được cảm xúc đã có và gõ được `:tên:`; các nút mở bảng chỉ hiện khi file
// này chạy.

// Tên emoji hiện ngay khi rê chuột, vì nhãn từ `title` phải chờ gần một giây. Cảm xúc thì kèm ai đã thả.
const emojiLabel = document.createElement("div");
emojiLabel.className = "emoji-label";
emojiLabel.setAttribute("aria-hidden", "true"); // trình đọc màn hình đã đọc alt
emojiLabel.popover = "manual"; // để nằm trên bảng chọn mà không đóng bảng
function hideEmojiLabel() {
  if (emojiLabel.isConnected) emojiLabel.hidePopover();
}
document.addEventListener("pointerover", (event) => {
  const holder = event.pointerType === "mouse"
    && (event.target.closest("button:has(> .emoji)") ?? event.target.closest(".emoji"));
  if (!holder) return hideEmojiLabel();
  const picture = holder.matches(".emoji") ? holder : holder.querySelector(".emoji");
  const people = holder.querySelector(".visually-hidden")?.textContent;
  // Bỏ title để trình duyệt không hiện thêm nhãn thứ hai
  holder.removeAttribute("title");
  picture.removeAttribute("title");
  emojiLabel.textContent = people ? `${picture.alt} ${people}` : picture.alt;
  document.body.append(emojiLabel);
  emojiLabel.showPopover();
  const place = holder.getBoundingClientRect();
  const above = place.top - emojiLabel.offsetHeight - 6;
  const left = place.left + (place.width - emojiLabel.offsetWidth) / 2;
  emojiLabel.style.top = `${above >= 4 ? above : place.bottom + 6}px`;
  emojiLabel.style.left = `${Math.max(4, Math.min(left, innerWidth - emojiLabel.offsetWidth - 4))}px`;
});
document.addEventListener("scroll", hideEmojiLabel, { capture: true, passive: true });
document.documentElement.addEventListener("pointerleave", hideEmojiLabel);

let stopPicking = new AbortController();
htmx.onLoad((content) => {
  const picker = content.querySelector("#emoji-picker");
  if (!picker?.showPopover) return;
  stopPicking.abort(); // thôi nghe thay cho cuộc trò chuyện trước
  stopPicking = new AbortController();
  document.getElementById("conversation").classList.add("has-emoji-picker");
  const choices = [...picker.querySelectorAll("[data-emoji]")];
  let openedBy = null;

  // Bấm ra ngoài thì trình duyệt tự đóng bảng trước khi có sự kiện click, nên phải nhớ từ lúc nhấn xuống
  let openWhenPressed = false;
  document.addEventListener("pointerdown", () => { openWhenPressed = picker.matches(":popover-open"); }, { capture: true, signal: stopPicking.signal });

  // Tô những emoji mình đã thả vào tin đang chọn
  function showOwnReactions() {
    const reactions = document.getElementById(openedBy.dataset.reactsTo);
    const own = [...reactions?.querySelectorAll('[aria-pressed="true"]') ?? []].map((button) => button.value);
    for (const choice of choices) {
      if (reactions) choice.setAttribute("aria-pressed", own.includes(choice.dataset.emoji));
      else choice.removeAttribute("aria-pressed");
    }
  }

  document.addEventListener("click", (event) => {
    const button = event.target.closest(".emoji-button");
    if (!button) return;
    const wasOpen = event.detail ? openWhenPressed : picker.matches(":popover-open"); // detail 0: bấm bằng phím
    if (wasOpen && openedBy === button) return picker.hidePopover();
    openedBy = button;
    // Bấm từ bảng nhấn giữ tin: bảng đó sắp đóng lại, nên đặt theo chính tin
    const anchor = (button.closest(".message-tools:popover-open")?.parentElement ?? button).getBoundingClientRect();
    showOwnReactions();
    picker.showPopover();
    // Đặt ngay trên nút, thiếu chỗ thì xuống dưới, và luôn nằm trọn trong màn hình
    const above = anchor.top - picker.offsetHeight - 6;
    const below = Math.min(anchor.bottom + 6, innerHeight - picker.offsetHeight - 8);
    picker.style.top = `${above >= 8 ? above : below}px`;
    picker.style.left = `${Math.max(8, Math.min(anchor.left, innerWidth - picker.offsetWidth - 8))}px`;
    choices[0].focus({ preventScroll: true });
  }, { signal: stopPicking.signal });

  // Mỗi lần thả thì máy chủ trả form mới, nên gửi lần lượt và tìm lại form trước mỗi lần gửi
  let lastReaction = Promise.resolve();
  let waiting = 0;
  function react(formId, emoji) {
    waiting += 1;
    lastReaction = lastReaction.then(async () => {
      const form = document.getElementById(formId);
      if (!form) return; // tin vừa bị xóa
      await htmx.ajax("POST", form.getAttribute("hx-post"), {
        source: form, target: form, swap: "outerHTML", values: { emoji },
      });
    }).catch((error) => console.error("Không thả được cảm xúc", error)).finally(() => {
      waiting -= 1;
      if (!waiting && openedBy) showOwnReactions();
    });
  }

  // chat-cards.js gửi emoji chọn nhanh khi nhấn giữ một tin
  picker.addEventListener("reaction-chosen", (event) => react(event.detail.formId, event.detail.emoji));

  picker.addEventListener("click", (event) => {
    if (event.target.closest("[data-closes]")) return picker.hidePopover();
    const choice = event.target.closest("[data-emoji]");
    if (!choice) return;
    if (openedBy.dataset.writesTo) {
      // Chọn bằng chuột thì gõ tiếp được ngay. Trên điện thoại thì không, để bàn phím khỏi bật lên che bảng.
      const returnsToWriting = event.detail > 0 && matchMedia("(pointer: fine)").matches;
      document.getElementById(openedBy.dataset.writesTo).dispatchEvent(
        new CustomEvent("emoji-chosen", { detail: { emoji: choice.dataset.emoji, returnsToWriting } }),
      );
      return;
    }
    choice.setAttribute("aria-pressed", choice.getAttribute("aria-pressed") !== "true");
    react(openedBy.dataset.reactsTo, choice.dataset.emoji);
  });
});
