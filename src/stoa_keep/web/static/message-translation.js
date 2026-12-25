// Dịch một tin sang tiếng Việt bằng bộ dịch có sẵn trong trình duyệt, nên app không gửi tin cho ai (ADR-0042).
// Trình duyệt không có bộ dịch thì mục "Dịch" không hiện.
(() => {
  if (!("Translator" in self && "LanguageDetector" in self)) return;
  document.documentElement.classList.add("can-translate");

  // Lần đầu dùng một ngôn ngữ thì trình duyệt phải tải bộ dịch về máy
  async function prepare(tool, options = {}) {
    const availability = await tool.availability(options);
    if (availability === "unavailable") return null;
    if (availability !== "available") showNotice("Trình duyệt đang tải bộ dịch về máy, chỉ cần một lần.");
    return tool.create(options);
  }

  async function translate(text) {
    const detector = await prepare(LanguageDetector);
    if (!detector) return { problem: "Trình duyệt này chưa dịch được tin nhắn." };
    const [{ detectedLanguage: language } = {}] = await detector.detect(text);
    if (language === "vi") return { problem: "Tin này đã là tiếng Việt." };
    if (!language || language === "und") return { problem: "Không nhận ra tin này viết bằng tiếng gì." };
    const translator = await prepare(Translator, { sourceLanguage: language, targetLanguage: "vi" });
    if (!translator) return { problem: "Trình duyệt này chưa dịch được ngôn ngữ của tin." };
    return { translation: await translator.translate(text) };
  }

  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-translates-message]");
    if (!button) return;
    const body = button.closest(".message").querySelector(".message-body");
    const shown = body.parentElement.querySelector(".message-translation");
    if (shown) return shown.remove(); // bấm lần nữa để ẩn bản dịch
    const words = body.cloneNode(true);
    for (const emoji of words.querySelectorAll("img")) emoji.remove();
    const text = words.textContent.trim();
    if (!text) return showNotice("Tin này không có chữ để dịch.");
    try {
      const { translation, problem } = await translate(text);
      if (problem) return showNotice(problem);
      if (!body.isConnected || body.parentElement.querySelector(".message-translation")) return;
      const line = document.createElement("p");
      line.className = "message-translation";
      line.lang = "vi";
      line.textContent = translation;
      body.after(line);
    } catch (error) {
      // Tải bộ dịch lâu quá thì trình duyệt đòi người dùng bấm lại
      const needsClick = error.name === "NotAllowedError";
      if (!needsClick) console.error("Không dịch được tin", error);
      showNotice(needsClick ? "Bộ dịch gần xong. Hãy bấm Dịch lần nữa." : "Chưa dịch được tin này. Hãy thử lại sau.", { isProblem: !needsClick });
    }
  });
})();
