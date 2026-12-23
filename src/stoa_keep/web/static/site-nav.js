// Menu nhiều mục hơn bề ngang thì cuộn ngang: đưa mục đang mở vào giữa và báo phía nào còn mục khuất,
// để style.css làm mờ mép phía đó. Không có JavaScript thì menu vẫn cuộn được bình thường.
(() => {
  const nav = document.querySelector(".site-nav");
  if (!nav) return;

  const markHiddenSides = () => {
    nav.toggleAttribute("data-more-left", nav.scrollLeft > 1);
    nav.toggleAttribute("data-more-right", nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 1);
  };

  const current = nav.querySelector("[aria-current]");
  if (current) {
    const offset = current.getBoundingClientRect().left - nav.getBoundingClientRect().left;
    nav.scrollLeft += offset - (nav.clientWidth - current.offsetWidth) / 2;
  }
  markHiddenSides();
  nav.addEventListener("scroll", markHiddenSides, { passive: true });
  new ResizeObserver(markHiddenSides).observe(nav);
})();
