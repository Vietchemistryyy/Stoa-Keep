// Trang mở đầu: lần lượt hiện từng câu trích dẫn, chữ hiện dần theo từng từ.
// Không có JavaScript thì trang vẫn hiện câu đầu tiên. Người dùng đã chọn "giảm chuyển động" trong hệ
// điều hành thì mọi thứ đứng yên.
(() => {
  const QUOTE_DURATION_MS = 9000;
  const WORD_DELAY_MS = 110;

  const opening = document.getElementById("opening");
  const toggle = document.getElementById("motion-toggle");
  const quotes = [...opening.querySelectorAll(".quote")];
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  for (const blockquote of opening.querySelectorAll("blockquote")) {
    const words = blockquote.textContent.trim().split(/\s+/);
    blockquote.replaceChildren(
      ...words.flatMap((word, index) => {
        const span = document.createElement("span");
        span.className = "word";
        span.textContent = word;
        span.style.animationDelay = `${index * WORD_DELAY_MS}ms`;
        return [span, " "];
      }),
    );
  }

  let currentIndex = 0;
  let timer = null;

  function showNextQuote() {
    quotes[currentIndex].classList.remove("is-current");
    currentIndex = (currentIndex + 1) % quotes.length;
    quotes[currentIndex].classList.add("is-current");
  }

  function setMoving(isMoving) {
    clearInterval(timer);
    timer = isMoving ? setInterval(showNextQuote, QUOTE_DURATION_MS) : null;
    opening.classList.toggle("is-paused", !isMoving);
    toggle.textContent = isMoving ? "Dừng chuyển động" : "Tiếp tục chuyển động";
  }

  toggle.hidden = false;
  toggle.addEventListener("click", () => setMoving(timer === null));
  setMoving(true);
})();
