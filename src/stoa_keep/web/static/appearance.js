// Mục "Giao diện" của trang hồ sơ: chọn là thấy ngay và tự lưu. Không có JavaScript thì có nút lưu.
(() => {
  const form = document.querySelector("[data-appearance-form]");
  const message = form.querySelector("[data-form-message]");
  const root = document.documentElement;
  let lastSave = Promise.resolve();
  let newestSave = 0;

  function showChoices() {
    const choices = new FormData(form);
    document.getElementById("dark-styles").media =
      form.querySelector("[name=color_mode]:checked").dataset.media;
    root.toggleAttribute("data-large-text", choices.has("has_large_text"));
    if (choices.has("has_still_scene")) root.dataset.motion = "still";
    else delete root.dataset.motion;
  }

  // Thay đúng phần cảnh nền, nên chỗ đang cuộn tới và con trỏ bàn phím giữ nguyên
  function showScene(page) {
    const theme = page.documentElement.dataset.theme;
    if (theme === root.dataset.theme) return;
    if (!theme || !root.dataset.theme) {
      location.reload(); // cảnh cơ bản không có hình của chủ đề để thay
      return;
    }
    const replaceScene = () => {
      root.dataset.theme = theme;
      for (const selector of [".scene-art", ".page-hero"]) {
        document.querySelector(selector).replaceWith(document.adoptNode(page.querySelector(selector)));
      }
    };
    if (document.startViewTransition && !wantsCalm()) document.startViewTransition(replaceScene);
    else replaceScene();
  }

  async function save(choices, saveNumber) {
    const response = await fetch(form.action, { method: "POST", body: choices });
    if (response.redirected && new URL(response.url).pathname === "/login") {
      goToLogin(response.url);
      return;
    }
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    if (saveNumber !== newestSave) return; // đã chọn tiếp thứ khác, chờ lần lưu cuối
    const problem = page.querySelector("[data-appearance-form] [data-form-message]:not([hidden])");
    if (!response.ok && !problem) throw new Error(`Máy chủ trả về mã ${response.status}`);
    message.textContent = problem?.textContent ?? "";
    message.hidden = !problem;
    if (problem) return;
    showScene(page);
    showNotice(form.dataset.savedMessage);
  }

  form.addEventListener("change", () => {
    showChoices();
    const choices = new URLSearchParams(new FormData(form));
    const saveNumber = ++newestSave;
    // Lần lượt từng lần lưu, để lựa chọn cuối cùng là cái được giữ
    lastSave = lastSave
      .then(() => save(choices, saveNumber))
      .catch((error) => {
        console.error("Không lưu được giao diện", error);
        showNotice("Chưa lưu được giao diện. Hãy thử lại.", { isProblem: true });
      });
  });
})();
