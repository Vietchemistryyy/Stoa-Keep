// Trang mở đầu: các câu trích dẫn lần lượt hiện ra, chữ hiện dần theo từng từ. Không có JavaScript
// thì trang vẫn hiện câu đầu tiên. Người dùng đã chọn "giảm chuyển động" trong hệ điều hành thì câu
// đầu tiên đứng yên.
(() => {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const quotes = [...document.querySelectorAll(".quote")];
  for (const quote of quotes) {
    const blockquote = quote.querySelector("blockquote");
    blockquote.replaceChildren(
      ...blockquote.textContent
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

  let currentIndex = 0;
  setInterval(() => {
    quotes[currentIndex].classList.remove("is-current");
    currentIndex = (currentIndex + 1) % quotes.length;
    quotes[currentIndex].classList.add("is-current");
  }, 9000);
})();
