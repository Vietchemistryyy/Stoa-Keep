// Câu đang gõ trong hồ sơ hiện ngay trên đá ở đầu trang. Chưa lưu thì mở lại trang là về câu cũ.
(() => {
  const showInscription = (input) => {
    for (const stone of document.querySelectorAll(".page-hero .inscription")) {
      stone.textContent = input.value.trim() || input.placeholder;
    }
  };
  const showIdeas = () => {
    document.querySelector(".inscription-ideas").hidden = false;
  };
  showIdeas();
  document.addEventListener("content-added", showIdeas); // lưu xong thì form được thay bằng bản mới

  document.addEventListener("input", (event) => {
    if (event.target.id === "inscription") showInscription(event.target);
  });
  document.addEventListener("click", (event) => {
    const idea = event.target.closest("[data-inscription-idea]");
    if (!idea) return;
    const input = document.getElementById("inscription");
    input.value = idea.textContent;
    input.dispatchEvent(new Event("input", { bubbles: true }));
  });
})();
