// Nút "Hiện" bên trong ô mật khẩu. Không có JavaScript thì nút không xuất hiện.
for (const button of document.querySelectorAll(".password-toggle")) {
  const input = button.parentElement.querySelector("input");
  button.hidden = false;
  button.addEventListener("click", () => {
    const willShow = input.type === "password";
    input.type = willShow ? "text" : "password";
    button.textContent = willShow ? "Ẩn" : "Hiện";
    button.setAttribute("aria-label", willShow ? "Ẩn mật khẩu" : "Hiện mật khẩu");
  });
}
