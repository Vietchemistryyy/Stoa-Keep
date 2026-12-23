// Gửi token CSRF theo mọi request của HTMX. Token nằm trong <meta name="csrf-token"> của base.html.
document.addEventListener("htmx:configRequest", (event) => {
  const token = document.querySelector('meta[name="csrf-token"]')?.content;
  if (token) event.detail.headers["X-CSRF-Token"] = token;
});

// Hết phiên đăng nhập thì máy chủ chuyển request sang /login. Đưa cả trang tới đó, thay vì nhét form
// đăng nhập vào giữa trang đang xem; đăng nhập xong thì quay lại đúng trang này.
document.addEventListener("htmx:beforeSwap", (event) => {
  if (new URL(event.detail.xhr.responseURL).pathname !== "/login") return;
  event.detail.shouldSwap = false;
  location.assign(`/login?next=${encodeURIComponent(location.pathname + location.search)}`);
});

// Nội dung HTMX vừa đặt vào trang cũng cần nút mở lịch như lúc mở trang
document.addEventListener("htmx:load", (event) => {
  if (event.target !== document.body) event.target.dispatchEvent(new CustomEvent("content-added", { bubbles: true }));
});
