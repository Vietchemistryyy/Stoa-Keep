// Ngọn đèn của ba trang cuối ngày: bấm là đèn nảy lên và đổi trạng thái ngay, không chờ máy chủ. Lưu không
// được thì đèn trở về như cũ. Không có JavaScript thì đèn vẫn là nút gửi form bình thường.
// Trạng thái máy chủ đã nhận nằm ở `value` của nút: "todo" là đèn đang sáng, bấm vào sẽ thành chưa xong.
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const lampMotions = new Map(); // id của gian hoặc dòng chứa đèn -> chuyển động đang chạy
const wantedLamps = new Map(); // id của nút đèn -> người dùng muốn sáng hay tắt, tới khi lưu xong
const requestTimes = new WeakMap();
let sendingLampId = null;
let lastSavedAt = 0;

const lightUp = {
  duration: 1200,
  lamp: [
    { transform: "none", easing: "cubic-bezier(0.2, 0.8, 0.4, 1)" },
    { offset: 0.2, transform: "translateY(-30%) rotate(-5deg)", easing: "cubic-bezier(0.5, 0, 0.8, 0.5)" },
    { offset: 0.4, transform: "translateY(5%) rotate(4deg)", easing: "ease-out" },
    { offset: 0.54, transform: "translateY(-6%) rotate(-3deg)", easing: "ease-in" },
    { offset: 0.68, transform: "translateY(0) rotate(2deg)", easing: "ease-in-out" },
    { offset: 0.84, transform: "translateY(0) rotate(-1deg)", easing: "ease-in-out" },
    { transform: "none" },
  ],
  flame: [
    { opacity: 0, transform: "scale(0.2)" },
    { offset: 0.2, opacity: 1, transform: "scale(1.4)" },
    { offset: 0.45, opacity: 1, transform: "scale(0.9)" },
    { opacity: 1, transform: "scale(1)" },
  ],
  glow: [
    { opacity: 0, transform: "scale(0.2)" },
    { offset: 0.35, opacity: 1, transform: "scale(1.35)" },
    { opacity: 1, transform: "scale(1)" },
  ],
};

const goOut = {
  duration: 800,
  lamp: [
    { transform: "none", easing: "ease-out" },
    { offset: 0.25, transform: "translateY(10%) rotate(4deg)", easing: "ease-in-out" },
    { offset: 0.5, transform: "translateY(-4%) rotate(-3deg)", easing: "ease-in-out" },
    { offset: 0.75, transform: "translateY(0) rotate(1.5deg)", easing: "ease-in-out" },
    { transform: "none" },
  ],
  flame: [
    { opacity: 1, transform: "scale(1)" },
    { offset: 0.5, opacity: 0, transform: "scale(0.2)" },
    { opacity: 0, transform: "scale(0.2)" },
  ],
  glow: [
    { opacity: 1, transform: "scale(1)" },
    { offset: 0.6, opacity: 0, transform: "scale(0.2)" },
    { opacity: 0, transform: "scale(0.2)" },
  ],
};

const settleDown = { duration: 800, lamp: goOut.lamp };
const hop = { duration: lightUp.duration, lamp: lightUp.lamp };
// Đèn bay tới nơi thì lửa đã cháy sẵn, chỉ còn đung đưa và tỏa quầng sáng
const hangUp = {
  duration: 1000,
  lamp: goOut.lamp,
  glow: [
    { opacity: 0.3, transform: "scale(0.4)" },
    { offset: 0.4, opacity: 1, transform: "scale(1.35)" },
    { opacity: 1, transform: "scale(1)" },
  ],
};

function lampHost(lamp) {
  return lamp.closest("li, label");
}

function startMotion(lamp, movement, elapsed = 0) {
  const parts = [
    [lamp, movement.lamp],
    [lamp.querySelector(".lamp-flame"), movement.flame],
    [lamp, movement.glow, "::after"],
  ];
  return parts.filter(([, frames]) => frames).map(([element, frames, pseudoElement]) => {
    const animation = element.animate(frames, { duration: movement.duration, pseudoElement });
    animation.currentTime = elapsed;
    return animation;
  });
}

function stopSwaying(lamp) {
  for (const animation of lamp.getAnimations()) {
    if (animation.animationName === "lamp-sway") animation.cancel();
  }
}

function moveLamp(lamp, movement) {
  if (reducedMotion.matches) return;
  const host = lampHost(lamp);
  const running = lampMotions.get(host.id || host);
  // Bấm liên tiếp thì đi tiếp từ chỗ đèn đang đứng, không giật về điểm đầu
  const transform = getComputedStyle(lamp).transform;
  for (const animation of running?.animations ?? []) animation.cancel();
  stopSwaying(lamp);
  const continued = { ...movement, lamp: [{ ...movement.lamp[0], transform }, ...movement.lamp.slice(1)] };
  lampMotions.set(host.id || host, {
    lamp, movement: continued, startedAt: performance.now(), animations: startMotion(lamp, continued),
  });
}

// HTMX thay cả hiên bằng bản mới: đèn mới chạy tiếp chuyển động của đèn cũ từ đúng chỗ đang dở
function resumeMotions() {
  for (const [hostId, motion] of lampMotions) {
    const elapsed = performance.now() - motion.startedAt;
    if (elapsed >= motion.movement.duration) {
      lampMotions.delete(hostId);
    } else if (!motion.lamp.isConnected) {
      const lamp = document.getElementById(hostId)?.querySelector(".lamp");
      if (!lamp) continue;
      motion.lamp = lamp;
      motion.animations = startMotion(lamp, motion.movement, elapsed);
    }
  }
}

// Đèn đang nảy thì không lay theo con chuột nữa, kẻo nảy xong lại giật sang giữa nhịp lay
document.addEventListener("animationstart", (event) => {
  if (event.animationName !== "lamp-sway") return;
  const host = lampHost(event.target);
  const motion = lampMotions.get(host.id || host);
  if (motion && performance.now() - motion.startedAt < motion.movement.duration) stopSwaying(event.target);
});

// Một bản sao của đèn bay từ chỗ cũ tới chỗ của `lamp` rồi biến mất, `land` chạy khi tới nơi
function flyTo(lamp, from, flame, land) {
  for (const flying of document.querySelectorAll(".flying-lamp")) {
    if (flying.dataset.destination === lampHost(lamp).id) flying.remove();
  }
  if (reducedMotion.matches) {
    land();
    return;
  }
  const to = lamp.getBoundingClientRect();
  const flying = document.createElement("span");
  flying.className = `lamp flying-lamp${flame ? " is-lit" : ""}`;
  flying.dataset.destination = lampHost(lamp).id;
  flying.setAttribute("aria-hidden", "true");
  flying.append(lamp.querySelector("svg").cloneNode(true));
  flying.style.left = `${to.left}px`;
  flying.style.top = `${to.top}px`;
  flying.style.width = `${to.width}px`;
  if (flame) flying.style.setProperty("--flame", flame);
  document.body.append(flying);
  const [x, y, scale] = [from.left - to.left, from.top - to.top, from.width / to.width];
  flying.animate([
    { transformOrigin: "0 0", transform: `translate(${x}px, ${y}px) scale(${scale})`, easing: "cubic-bezier(0.3, 0, 0.6, 1)" },
    { transformOrigin: "0 0", offset: 0.6, transform: `translate(${x * 0.35}px, ${y * 0.2 - 24}px) scale(1.08) rotate(-7deg)`, easing: "ease-in-out" },
    { transformOrigin: "0 0", transform: "none" },
  ], { duration: 650 }).onfinish = () => {
    if (!flying.isConnected) return; // đã có chuyến bay mới hơn tới cùng chỗ
    flying.remove();
    land();
  };
}

// Thắp và tắt đèn của việc

function isSavedAsLit(button) {
  return button.value === "todo";
}

function showWantedLamps() {
  for (const [id, isLit] of wantedLamps) {
    const button = document.getElementById(id);
    if (button) lampHost(button).classList.toggle("is-lit", isLit);
  }
}

// Mỗi lúc chỉ gửi một việc: trả lời của việc trước thay cả hiên nên không được chen vào việc sau
function sendNextLamp() {
  if (sendingLampId) return;
  for (const [id, isLit] of wantedLamps) {
    const button = document.getElementById(id);
    if (!button || isSavedAsLit(button) === isLit) {
      wantedLamps.delete(id);
      continue;
    }
    sendingLampId = id;
    // Lỗi mạng đã được xử lý ở htmx:afterRequest bên dưới, ở đây chỉ tránh báo lỗi lần hai
    htmx.ajax("POST", button.form.action, { source: button.form, values: { status: button.value } }).catch(() => {});
    return;
  }
}

document.addEventListener("click", (event) => {
  const button = event.target.closest("button.lamp");
  if (!button) return;
  event.preventDefault();
  const isLit = !lampHost(button).classList.contains("is-lit");
  wantedLamps.set(button.id, isLit);
  lampHost(button).classList.toggle("is-lit", isLit);
  moveLamp(button, isLit ? lightUp : goOut);
  sendNextLamp();
});

function finishSending({ successful, requestConfig }) {
  const id = sendingLampId;
  const button = document.getElementById(id);
  const sentLit = requestConfig.parameters.status === "done";
  sendingLampId = null;
  if (successful) {
    lastSavedAt = performance.now();
    if (button) button.value = sentLit ? "todo" : "done";
  } else {
    wantedLamps.delete(id);
    if (button && lampHost(button).classList.contains("is-lit") !== isSavedAsLit(button)) {
      lampHost(button).classList.toggle("is-lit", isSavedAsLit(button));
      moveLamp(button, isSavedAsLit(button) ? lightUp : goOut);
    }
  }
  setTimeout(sendNextLamp);
}

// Chọn màu đèn tối nay: đèn vừa chọn bay lên treo ở gian của ngày đang viết

let savedNight = null; // đèn của ngày đang viết theo bản đã lưu, để trở về khi lưu không được

function currentNight() {
  return document.querySelector("#reflection-week a[aria-current]")?.closest("li");
}

function showNight(night, { isLit, flame }) {
  night.classList.toggle("is-lit", isLit);
  if (flame) night.style.setProperty("--flame", flame);
  else night.style.removeProperty("--flame");
}

function readNight(night) {
  return { isLit: night.classList.contains("is-lit"), flame: night.style.getPropertyValue("--flame") };
}

document.addEventListener("change", (event) => {
  if (!event.target.matches(".flame-choices input")) return;
  const choice = event.target.closest("label");
  const lamp = choice.querySelector(".lamp");
  const flame = choice.style.getPropertyValue("--flame");
  moveLamp(lamp, hop);
  const night = currentNight();
  if (!night) return;
  savedNight ??= readNight(night);
  flyTo(night.querySelector(".lamp"), lamp.getBoundingClientRect(), flame, () => {
    const landedNight = currentNight();
    if (event.target.checked) showNight(landedNight, { isLit: Boolean(flame) || savedNight?.isLit || false, flame });
    const landedLamp = landedNight.querySelector(".lamp");
    landedLamp.querySelector(".lamp-glass").style.transition = "none"; // đèn bay tới đã mang màu mới
    moveLamp(landedLamp, landedNight.classList.contains("is-lit") ? hangUp : settleDown);
  });
});

function finishSavingNight(successful) {
  const night = currentNight();
  if (!night || !savedNight) return;
  if (successful) {
    savedNight = null; // hiên vừa được thay bằng bản đã lưu
    return;
  }
  showNight(night, savedNight);
  savedNight = null;
  moveLamp(night.querySelector(".lamp"), settleDown);
}

// Nối với HTMX

let lampsBefore = new Map();
let wasNightLit = false;

document.addEventListener("htmx:beforeSend", (event) => {
  requestTimes.set(event.detail.xhr, performance.now());
});

document.addEventListener("htmx:beforeSwap", (event) => {
  // Bản hiên lấy từ trước lần lưu gần nhất đã cũ; lần tải sau đó đang xếp hàng và sẽ thay nó
  const { requestConfig, xhr } = event.detail;
  if (requestConfig.verb === "get" && requestTimes.get(xhr) < lastSavedAt) event.detail.shouldSwap = false;
  lampsBefore = new Map([...document.querySelectorAll("button.lamp")].map((lamp) => (
    [lamp.id, { wasInPorch: lamp.closest(".bay") !== null, place: lamp.getBoundingClientRect() }]
  )));
  wasNightLit = currentNight()?.classList.contains("is-lit");
});

// Việc vừa chuyển sang hôm nay: đèn bay từ kệ lên hiên. Việc mới thêm: đèn được treo lên.
function welcomeNewLamps() {
  if (lampsBefore.size === 0) return;
  for (const lamp of document.querySelectorAll(".bay button.lamp")) {
    const before = lampsBefore.get(lamp.id);
    if (before?.wasInPorch) continue;
    const isLit = lampHost(lamp).classList.contains("is-lit");
    if (!before) {
      moveLamp(lamp, isLit ? lightUp : settleDown);
      continue;
    }
    const waiting = reducedMotion.matches ? null : lamp.animate([{ opacity: 0 }, { opacity: 0 }], { duration: 5000 });
    flyTo(lamp, before.place, isLit ? "#f0b13f" : "", () => {
      waiting?.cancel();
      moveLamp(lamp, isLit ? hangUp : settleDown);
    });
  }
  lampsBefore = new Map();
}

document.addEventListener("htmx:afterSwap", () => {
  showWantedLamps();
  resumeMotions();
  welcomeNewLamps();
  const night = currentNight();
  if (night?.classList.contains("is-lit") && !wasNightLit) moveLamp(night.querySelector(".lamp"), lightUp);
});

// HTMX đặt lại class theo bản của máy chủ sau khi thay xong, nên áp trạng thái người dùng muốn thêm lần nữa
document.addEventListener("htmx:afterSettle", showWantedLamps);

// Nghe ở pha capture vì form suy ngẫm không để sự kiện này đi tiếp lên trang
document.addEventListener("htmx:afterRequest", (event) => {
  const { requestConfig, successful } = event.detail;
  if (sendingLampId && requestConfig.elt.querySelector?.("button.lamp")?.id === sendingLampId) finishSending(event.detail);
  else if (requestConfig.elt.matches?.(".reflection-form")) finishSavingNight(successful);
}, true);
