// Gửi token CSRF theo mọi request của HTMX. Token nằm trong <meta name="csrf-token"> của base.html.
document.addEventListener("htmx:configRequest", (event) => {
  const token = document.querySelector('meta[name="csrf-token"]')?.content;
  if (token) event.detail.headers["X-CSRF-Token"] = token;
});
