// Kéo rìa phải của danh sách chat để đổi độ rộng, nhấp đúp để về như cũ. Độ rộng nhớ trên máy này; giới hạn hẹp
// nhất và rộng nhất nằm trong groups.css. Script không `defer` để danh sách hiện ra đã đúng độ rộng.
(() => {
  const handle = document.currentScript.previousElementSibling;
  const page = handle.parentElement;
  const list = document.getElementById("chat-list");

  const describe = () => handle.setAttribute("aria-valuenow", Math.round((list.offsetWidth / page.offsetWidth) * 100));
  const resize = (width) => {
    page.style.setProperty("--chosen-list-width", `${width}px`);
    describe();
  };
  // Lưu độ rộng thật sau khi CSS giới hạn, để lần kéo sau không phải kéo bù phần thừa
  const save = () => localStorage.setItem("chat-list-width", list.offsetWidth);

  handle.hidden = false;
  const savedWidth = Number(localStorage.getItem("chat-list-width"));
  if (savedWidth) resize(savedWidth);
  else describe();
  addEventListener("resize", describe);

  let drag = null;
  handle.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    event.preventDefault(); // không bôi đen chữ trong lúc kéo
    handle.setPointerCapture(event.pointerId);
    drag = { startX: event.clientX, startWidth: list.offsetWidth, hasMoved: false };
  });
  handle.addEventListener("pointermove", (event) => {
    if (!drag || event.clientX === drag.startX && !drag.hasMoved) return;
    drag.hasMoved = true;
    handle.classList.add("is-dragging");
    resize(drag.startWidth + event.clientX - drag.startX);
  });
  handle.addEventListener("lostpointercapture", () => {
    if (drag?.hasMoved) save();
    drag = null;
    handle.classList.remove("is-dragging");
  });

  handle.addEventListener("dblclick", () => {
    page.style.removeProperty("--chosen-list-width");
    localStorage.removeItem("chat-list-width");
    describe();
  });
  handle.addEventListener("keydown", (event) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    resize(list.offsetWidth + (event.key === "ArrowRight" ? 16 : -16));
    save();
  });
})();
