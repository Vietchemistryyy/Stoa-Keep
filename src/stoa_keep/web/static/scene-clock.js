// Giữ cảnh nền chạy tiếp khi sang trang khác, thay vì quay về hoàng hôn: mọi trang trong cùng một tab
// tính giờ từ lần mở đầu tiên. Script chặn vẽ (blocking="render") để trang mới hiện ra đúng cảnh ngay.
(() => {
  let startedAt = Date.now();
  try {
    startedAt = Number(sessionStorage.getItem("stoa-scene-started-at")) || startedAt;
    sessionStorage.setItem("stoa-scene-started-at", String(startedAt));
  } catch (error) {
    console.warn("Không lưu được giờ của cảnh nền, cảnh sẽ chạy lại từ đầu", error);
  }

  for (const animation of document.getAnimations()) {
    if (animation.effect.target.closest(".stoa-scene")) {
      animation.currentTime = Date.now() - startedAt;
    }
  }
})();
