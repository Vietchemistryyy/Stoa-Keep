// Menu tài khoản và chuông thông báo đóng lại khi bấm ra ngoài, khi con trỏ bàn phím rời đi, hoặc khi bấm Esc.
(() => {
  const closeUnlessInside = (event) => {
    const menu = document.querySelector(".header-menu[open]");
    if (menu && !menu.contains(event.target)) menu.open = false;
  };
  document.addEventListener("pointerdown", closeUnlessInside);
  document.addEventListener("focusin", closeUnlessInside);

  document.addEventListener("keydown", (event) => {
    const menu = document.querySelector(".header-menu[open]");
    if (event.key !== "Escape" || !menu) return;
    menu.open = false;
    menu.querySelector("summary").focus();
  });

  // Bấm Back quay lại trang này thì menu không còn mở sẵn
  addEventListener("pagehide", () => {
    const menu = document.querySelector(".header-menu[open]");
    if (menu) menu.open = false;
  });
})();
