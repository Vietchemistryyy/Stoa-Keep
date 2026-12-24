// Trang mở đầu và cuối trang chủ: các câu trích dẫn lần lượt hiện ra, chữ hiện dần theo từng từ. Ở trang
// chủ, nhấn vào thì sang câu kế tiếp ngay. Không có JavaScript thì trang vẫn hiện câu đầu tiên. Người
// dùng đã chọn "giảm chuyển động" trong hệ điều hành thì câu đứng yên cho tới khi được nhấn.
(() => {
  const container = document.querySelector(".quotes");
  const quotes = [...container.querySelectorAll(".quote")];
  const marks = document.querySelectorAll(".quote-marks i");
  const link = container.closest("a");
  let currentIndex = quotes.findIndex((quote) => quote.classList.contains("is-current"));
  let timer;

  function showNextQuote() {
    quotes[currentIndex].classList.remove("is-current");
    marks[currentIndex]?.classList.remove("is-current");
    currentIndex = (currentIndex + 1) % quotes.length;
    quotes[currentIndex].classList.add("is-current");
    marks[currentIndex]?.classList.add("is-current");
  }

  function restartTimer() {
    clearInterval(timer);
    timer = setInterval(() => {
      // Đang dùng bàn phím đứng ở câu này thì không đổi câu giữa chừng
      if (!link?.matches(":focus-visible")) showNextQuote();
    }, 9000);
  }

  const isCalm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  link?.addEventListener("click", (event) => {
    event.preventDefault();
    showNextQuote();
    if (!isCalm) restartTimer();
  });
  if (isCalm) return;

  link?.classList.add("is-rotating");
  for (const text of container.querySelectorAll(".quote-text")) {
    text.replaceChildren(
      ...text.textContent
        .trim()
        .split(/\s+/)
        .flatMap((word, index) => {
          const span = document.createElement("span");
          span.className = "word";
          span.textContent = word;
          span.style.animationDelay = `${index * 110}ms`;
          return [span, " "];
        }),
    );
  }

  // Chỉ chạy khi câu đang nằm trong màn hình, để cuộn xuống cuối trang chủ vẫn gặp câu mở đầu trước
  new IntersectionObserver(([entry]) => {
    if (entry.isIntersecting) restartTimer();
    else clearInterval(timer);
  }).observe(container);
})();
