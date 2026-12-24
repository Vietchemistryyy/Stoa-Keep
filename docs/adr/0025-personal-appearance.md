# ADR-0025: Giao diện tự chọn, chế độ tối và chủ đề của admin

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

Người dùng muốn tự chọn chủ đề và giao diện sáng tối (#137). Cảnh nền đang là một lựa chọn chung do admin quản lý
(ADR-0011), và mọi chủ đề đều vẽ cho nền sáng. App có 18 chủ đề, nên không thể vẽ tay thêm 18 bản tối.

## Quyết định

Thứ tự chọn chủ đề cho mỗi lần mở trang:

1. Chủ đề admin đang xem thử trên trình duyệt đó.
2. Chủ đề người dùng tự chọn, nếu admin không tắt chủ đề đó.
3. Lịch chung: chủ đề admin chọn cho mọi người, rồi tới dịp lễ, rồi tới mùa.

Admin tắt một chủ đề thì nó biến mất khỏi danh sách chọn. Lựa chọn cũ vẫn nằm trong database, nên bật lại là có lại.

Chế độ tối:

- Nằm trọn trong `dark.css`, nạp sau cùng. `base.html` đặt thuộc tính `media` của thẻ link: `all` khi chọn Tối,
  `(prefers-color-scheme: dark)` khi chọn Theo máy, `not all` khi chọn Sáng. Trang hiện đúng màu ngay từ đầu, không
  cần JavaScript.
- Mỗi chủ đề đặt `--theme-accent`. Nền, ô, chữ và nút của bản tối đều pha từ màu này, nên thêm chủ đề mới không phải
  khai báo thêm gì cho bản tối.
- Cảnh đầu trang thành cảnh đêm bằng màu đêm có sẵn của trang mở đầu (`--night-*`, `--land-*`). Mặt trời thành trăng.
- Mặc định là Sáng, để người đang dùng không bị đổi giao diện khi họ chưa chọn.

Lựa chọn lưu ở bốn cột của bảng `user`, vì trang nào cũng cần và `user` đã được đọc sẵn ở mọi request.

## Phương án đã cân nhắc

- Lưu trong trình duyệt: không cần migration, nhưng đổi máy là mất, và trang nháy sáng trước khi script chạy.
- Hàm `light-dark()` của CSS: phải viết lại mọi khai báo màu của 18 chủ đề, và không dùng được cho cả gradient.
- Đảo màu cả trang bằng `filter`: nhanh, nhưng làm sai màu cờ, ảnh đại diện và ảnh trong chat.
- Chủ đề của admin luôn thắng: người dùng chọn xong mà cảnh không đổi thì khó hiểu.

## Hệ quả

- CSS mới phải dùng biến màu, không ghi mã màu cứng, thì mới đúng ở bản tối. Chỗ buộc phải ghi cứng thì thêm vào
  `dark.css`.
- Trang mở đầu và đăng nhập không đổi, vì lúc đó chưa biết người dùng là ai và cảnh ở đó vốn đã trầm.
