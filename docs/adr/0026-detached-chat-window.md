# ADR-0026: Chat tách khỏi trang bằng cửa sổ bật lên

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

Người dùng muốn thu nhỏ trang web mà vẫn còn một khung chat nhỏ, như Telegram trên máy tính. App tải lại cả trang
mỗi khi đổi mục, nên thứ gì gắn với trang đang mở đều mất theo.

## Quyết định

- Mở `/groups/window` bằng `window.open` ở dạng cửa sổ bật lên. Cửa sổ sống độc lập: thu nhỏ, đổi mục hay đóng
  trang chính thì chat vẫn còn. Trình duyệt nào trên máy tính cũng có.
- Mỗi trình duyệt chỉ có một cửa sổ. Khi cửa sổ đang mở, nút chat ở trang chính đưa nó lên thay vì mở khung nhỏ.
- Cửa sổ riêng hỏi tin mới tới hai giờ sau lần chạm cuối, thay vì mười phút, vì người dùng để nó đó mà làm việc
  khác. Cửa sổ bị ẩn hẳn thì không hỏi.

## Phương án đã cân nhắc

- Document Picture-in-Picture: luôn nằm trên mọi cửa sổ khác, nhưng tự đóng khi trang mở ra nó đổi sang mục khác,
  Safari không có, và mỗi lần mở phải bấm lại.
- Cài app thành ứng dụng (PWA): có cửa sổ riêng, nhưng là cả app chứ không phải khung chat, và người dùng phải cài.

## Hệ quả

- Cửa sổ khác có thể che khung chat.
- Trình duyệt có thể chặn cửa sổ bật lên; khi đó app chỉ cách cho phép.
- Khi cửa sổ riêng còn mở và nhìn thấy được, máy chủ miễn phí không được ngủ.
