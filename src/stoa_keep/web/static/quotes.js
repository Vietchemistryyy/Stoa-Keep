// Trang mở đầu và cuối trang chủ: các câu trích dẫn tự lần lượt hiện ra, chữ hiện dần theo từng từ. Ở trang
// chủ, mỗi câu thắp thêm một ngọn đèn; đủ đèn thì bắt đầu lại. Không có JavaScript thì trang vẫn hiện câu
// đầu tiên. Người dùng đã chọn "giảm chuyển động" trong hệ điều hành thì câu vẫn tự đổi, nhưng đổi ngay
// chứ không mờ dần (style.css tắt mọi hiệu ứng).
(() => {
  const container = document.querySelector(".quotes");
  const quotes = [...container.querySelectorAll(".quote")];
  const lamps = document.querySelectorAll(".quote-lamps .lamp");
  let currentIndex = 0;
  let timer;

  function showNextQuote() {
    quotes[currentIndex].classList.remove("is-current");
    currentIndex = (currentIndex + 1) % quotes.length;
    quotes[currentIndex].classList.add("is-current");
    lamps.forEach((lamp, index) => lamp.classList.toggle("is-lit", index <= currentIndex));
  }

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
    clearInterval(timer);
    if (entry.isIntersecting) timer = setInterval(showNextQuote, 7000);
  }).observe(container);
})();
