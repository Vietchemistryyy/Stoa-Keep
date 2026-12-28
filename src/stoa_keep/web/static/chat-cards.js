// Khung nổi trong chat: ai đã thả cảm xúc, thẻ cá nhân, nơi nhận tin chuyển tiếp, thanh thao tác khi rê chuột vào
// một tin, và chính thanh đó mở thành bảng khi nhấn giữ tin trên màn chạm.
// Nghe ở document nên chạy được cả với tin tới sau và khung chat nhỏ. Không có JavaScript thì bấm cảm xúc là
// thả cùng hoặc bỏ, và các nút của tin vẫn dùng được bằng bàn phím.
(() => {
  let latestOpening = 0; // tải xong mà đã mở thẻ khác hoặc chuột đã rời đi thì bỏ

  const openCard = async (opener, takesFocus) => {
    latestOpening += 1;
    const opening = latestOpening;
    const card = document.getElementById("chat-card");
    const anchor = opener.getBoundingClientRect();
    const address = opener.dataset.opensCard + (opener.closest("#chat-window") ? "?in_window=true" : "");
    card.replaceChildren();
    await htmx.ajax("GET", address, { source: card, target: card, swap: "innerHTML" });
    if (opening !== latestOpening || !card.isConnected || !card.childElementCount) return; // đã sang chỗ khác, hoặc tải không được
    card.showPopover();
    // Đặt ngay trên chỗ bấm, thiếu chỗ thì xuống dưới. Điện thoại thì CSS đặt ở đáy màn hình
    const above = anchor.top - card.offsetHeight - 6;
    const below = Math.max(8, Math.min(anchor.bottom + 6, innerHeight - card.offsetHeight - 8));
    card.style.setProperty("--card-top", `${above >= 8 ? above : below}px`);
    card.style.setProperty("--card-left", `${Math.max(8, Math.min(anchor.left, innerWidth - card.offsetWidth - 8))}px`);
    if (takesFocus) card.querySelector("a, button")?.focus({ preventScroll: true });
  };

  document.addEventListener("click", (event) => {
    const opener = event.target.closest("[data-opens-card]");
    if (!opener || !document.getElementById("chat-card")?.showPopover) return;
    event.preventDefault(); // nút cảm xúc nằm trong form, bấm chỉ để xem
    clearTimeout(hoverTimer);
    clearTimeout(leaveTimer);
    hoveredPerson = null; // đã bấm thì thẻ ở lại tới khi bấm ra ngoài
    openCard(opener, true);
  });

  // ---------- Rê chuột vào ảnh đại diện hoặc tên được nhắc, chỉ trên máy tính ----------

  let hoverTimer = 0;
  let leaveTimer = 0;
  let hoveredPerson = null; // người có thẻ đang mở vì rê chuột

  document.addEventListener("pointerover", (event) => {
    const card = document.getElementById("chat-card");
    if (event.pointerType !== "mouse" || !card?.showPopover || !matchMedia("(min-width: 861px)").matches) return;
    const person = event.target.closest(".opens-person");
    clearTimeout(hoverTimer);
    clearTimeout(leaveTimer);
    if (card.contains(event.target) || (person && person === hoveredPerson)) return;
    if (hoveredPerson) {
      // Chờ một chút để kịp đưa chuột từ ảnh sang thẻ
      leaveTimer = setTimeout(() => {
        hoveredPerson = null;
        latestOpening += 1;
        if (!card.matches(":focus-within")) card.hidePopover();
      }, 250);
    }
    if (!person || event.buttons) return;
    hoverTimer = setTimeout(() => {
      // Không đóng mất bảng emoji hay thẻ người dùng đang dùng. Không lấy con trỏ khỏi ô đang gõ
      if (!person.isConnected || document.querySelector(":popover-open")) return;
      hoveredPerson = person;
      openCard(person, false);
    }, 400);
  });

  // Trên điện thoại khung là bảng có nền tối: bấm ra ngoài chỉ để đóng, không bấm luôn thứ nằm bên dưới
  let isDismissing = false;
  document.addEventListener("pointerdown", (event) => {
    const card = document.getElementById("chat-card");
    isDismissing = Boolean(card?.matches(":popover-open")) && !card.contains(event.target)
      && matchMedia("(max-width: 860px)").matches;
  }, true);
  document.addEventListener("click", (event) => {
    if (!isDismissing) return;
    isDismissing = false;
    event.preventDefault();
    event.stopPropagation();
  }, true);
  // Nghe ở pha capture, vì khung chat nhỏ không cho sự kiện này nổi lên tới document
  document.addEventListener("htmx:afterRequest", (event) => {
    if (!event.target.matches("[data-closes-card]") || !event.detail.successful) return;
    const { forwardsTo } = event.target.dataset;
    document.getElementById("chat-card")?.hidePopover();
    if (!forwardsTo) return;
    showNotice(`Đã chuyển tiếp tới ${forwardsTo}.`);
    document.body.dispatchEvent(new Event("conversations-changed"));
  }, true);

  // ---------- Thanh thao tác của một tin ----------

  const quickReactions = (message, count) => {
    const row = document.createElement("div");
    row.className = "quick-reactions";
    const own = [...message.querySelectorAll('.reactions [aria-pressed="true"]')].map((button) => button.value);
    for (const choice of [...document.querySelectorAll("#emoji-picker [data-emoji]")].slice(0, count)) {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.quickReaction = choice.dataset.emoji;
      button.setAttribute("aria-pressed", own.includes(choice.dataset.emoji));
      button.append(choice.querySelector("img").cloneNode());
      row.append(button);
    }
    return row;
  };

  // Thanh nằm ngay trên bong bóng; phần đó đã cuộn khuất thì thanh nằm ở mép trên của khung tin
  let preparedMessage = null;
  const prepareTools = (message) => {
    const bar = message.querySelector(".message-tools");
    if (!bar || bar.matches(":popover-open")) return;
    bar.querySelector(".quick-reactions")?.remove();
    bar.prepend(quickReactions(message, 4));
    const top = (message.querySelector(".message-image, .message-body") ?? bar.parentElement).getBoundingClientRect().top;
    const edge = message.closest(".message-scroll").getBoundingClientRect().top;
    const place = Math.max(top - bar.offsetHeight + 6, edge + 4) - bar.parentElement.getBoundingClientRect().top;
    bar.style.setProperty("--tools-top", `${place}px`);
  };
  document.addEventListener("pointerover", (event) => {
    if (event.pointerType !== "mouse") return;
    const message = event.target.closest(".message");
    if (message === preparedMessage) return;
    preparedMessage = message;
    if (message) prepareTools(message);
  });
  document.addEventListener("focusin", (event) => {
    const bar = event.target.closest(".message-tools");
    if (bar && !bar.querySelector(".quick-reactions")) prepareTools(bar.closest(".message"));
  });

  // Đặt menu ba chấm trước khi trình duyệt mở nó (popovertarget): dưới nút, nửa dưới màn hình thì ở trên nút
  document.addEventListener("click", (event) => {
    const button = event.target.closest(".opens-message-menu");
    if (!button) return;
    const anchor = button.getBoundingClientRect();
    const opensDown = anchor.bottom < innerHeight / 2;
    const menu = document.getElementById(button.getAttribute("popovertarget"));
    menu.style.setProperty("--menu-top", opensDown ? `${anchor.bottom + 6}px` : "auto");
    menu.style.setProperty("--menu-bottom", opensDown ? "auto" : `${innerHeight - anchor.top + 6}px`);
    menu.style.setProperty("--menu-right", `${Math.max(8, Math.min(innerWidth - anchor.right, innerWidth - 220))}px`);
  });

  const copyMessage = async (text) => {
    try {
      await navigator.clipboard.writeText(text);
      showNotice("Đã sao chép.");
    } catch (error) {
      console.error("Không sao chép được tin", error);
      showNotice("Trình duyệt không cho sao chép. Hãy bôi đen chữ rồi sao chép.", { isProblem: true });
    }
  };
  document.addEventListener("click", (event) => {
    const message = event.target.closest(".message-tools")?.closest(".message");
    if (!message) return;
    const quick = event.target.closest("[data-quick-reaction]");
    if (quick) {
      quick.setAttribute("aria-pressed", quick.getAttribute("aria-pressed") !== "true");
      document.getElementById("emoji-picker").dispatchEvent(new CustomEvent("reaction-chosen", {
        detail: { formId: message.querySelector(".reactions").id, emoji: quick.dataset.quickReaction },
      }));
    }
    if (event.target.closest("[data-copies-message]")) copyMessage(message.querySelector(".message-text").dataset.text);
    const menu = event.target.closest(".message-choice:not(summary)")?.closest(".message-menu:popover-open");
    if (menu) setTimeout(() => menu.hidePopover()); // chờ mục vừa bấm làm xong việc của nó
  });

  // ---------- Nhấn giữ một tin ----------

  let tools = null; // bảng đang mở
  let holdTimer = 0;
  let pressedAt = null;
  let hasJustOpened = false; // ngón tay chưa nhấc lên từ lúc bảng mở

  const closeTools = () => {
    if (!tools) return;
    const closing = tools;
    tools = null;
    closing.closest(".message")?.classList.remove("is-held");
    closing.querySelector(".quick-reactions")?.remove();
    closing.querySelector(".delete-task[open]")?.removeAttribute("open");
    if (closing.isConnected) closing.hidePopover();
    closing.removeAttribute("popover");
  };

  const openTools = (message) => {
    closeTools();
    tools = message.querySelector(".message-tools");
    // manual: loại auto tự đóng ngay khi ngón tay đang nhấn giữ nhấc lên
    tools.popover = "manual";
    tools.querySelector(".quick-reactions")?.remove();
    tools.prepend(quickReactions(message, 6));
    message.classList.add("is-held");
    tools.showPopover();
    hasJustOpened = true;
  };

  document.addEventListener("pointerdown", (event) => {
    hasJustOpened = false;
    clearTimeout(holdTimer);
    const message = event.target.closest(".message");
    if (event.pointerType !== "touch" || !event.isPrimary || tools || !message) return;
    if (event.target.closest(".reactions, .message > .opens-person") || !message.querySelector(".message-tools")?.showPopover) return;
    pressedAt = [event.clientX, event.clientY];
    holdTimer = setTimeout(() => openTools(message), 450);
  });
  document.addEventListener("pointermove", (event) => {
    if (pressedAt && Math.hypot(event.clientX - pressedAt[0], event.clientY - pressedAt[1]) > 10) clearTimeout(holdTimer);
  }, { passive: true });
  for (const name of ["pointerup", "pointercancel"]) document.addEventListener(name, () => clearTimeout(holdTimer));
  // Trình duyệt trên Android mở menu của nó khi nhấn giữ đường dẫn hay ảnh
  document.addEventListener("contextmenu", (event) => {
    if (tools && hasJustOpened) event.preventDefault();
  });

  document.addEventListener("click", (event) => {
    if (!tools) return;
    if (hasJustOpened || !tools.contains(event.target)) {
      // Cú nhấc tay sau khi nhấn giữ, hoặc bấm ra ngoài: không được mở ảnh hay đường dẫn nằm bên dưới
      event.preventDefault();
      event.stopPropagation();
      if (!hasJustOpened) closeTools();
      return;
    }
    // Chờ nút vừa bấm làm xong việc của nó
    if (!event.target.closest(".delete-task")) setTimeout(closeTools);
  }, true);
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !tools) return;
    event.stopPropagation();
    closeTools();
  }, true);
})();
