// Người dùng muốn ít chuyển động: chọn "Cảnh đứng yên" trong hồ sơ, hoặc chọn trong cài đặt của máy.
function wantsCalm() {
  return document.documentElement.dataset.motion === "still" || matchMedia("(prefers-reduced-motion: reduce)").matches;
}
