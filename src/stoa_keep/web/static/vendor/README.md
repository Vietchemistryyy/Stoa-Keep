# Thư viện JavaScript tải về

Tự để trong repo thay vì nạp từ CDN, để Content-Security-Policy chỉ cho phép script từ chính app và trang
vẫn chạy khi CDN hỏng. Không sửa tay các file `.js` ở đây.

| File | Gói npm | Phiên bản | File trong gói | Giấy phép |
|---|---|---|---|---|
| `htmx.min.js` | [htmx.org](https://www.npmjs.com/package/htmx.org) | 2.0.11 | `dist/htmx.min.js` | 0BSD |
| `alpine-csp.min.js` | [@alpinejs/csp](https://www.npmjs.com/package/@alpinejs/csp) | 3.17.6 | `dist/cdn.min.js` | MIT, xem `alpine-LICENSE.md` |

Dùng bản `@alpinejs/csp` chứ không phải `alpinejs`: bản thường chạy biểu thức bằng `new Function`, thứ mà
Content-Security-Policy của app chặn.

## Cập nhật

Xem phiên bản mới bằng `npm view htmx.org version` và `npm view @alpinejs/csp version`, đọc changelog, rồi
chạy trong thư mục này (đổi số phiên bản):

```bash
curl --fail https://registry.npmjs.org/htmx.org/-/htmx.org-2.0.11.tgz \
  | tar --extract --gzip --to-stdout package/dist/htmx.min.js > htmx.min.js
curl --fail https://registry.npmjs.org/@alpinejs/csp/-/csp-3.17.6.tgz \
  | tar --extract --gzip --to-stdout package/dist/cdn.min.js > alpine-csp.min.js
```

Sau đó sửa bảng ở trên, chạy test, và mở trang chủ nhấn vào câu trích dẫn cuối trang để chắc HTMX còn chạy.
HTMX 4 đổi nhiều hành vi mặc định so với bản 2, nên việc lên bản 4 cần một issue riêng.
