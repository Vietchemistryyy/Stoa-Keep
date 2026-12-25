# ADR-0012: Lưu ảnh đại diện trong database, mã hóa lại khi nhận

- Trạng thái: Đề xuất
- Ngày: 2026-12-23

## Bối cảnh

Người dùng cần đặt được ảnh đại diện. App sẽ chạy trên Render Free (ADR-0003), nơi file ghi vào ổ đĩa mất
sau mỗi lần khởi động lại. File gửi lên có thể giả dạng ảnh, bung ra rất lớn khi giải mã, hoặc mang theo
vị trí chụp.

## Quyết định

- Ảnh nằm trong bảng `user_avatar` của PostgreSQL, mỗi user một dòng, xóa user thì xóa theo (ADR-0007).
- Chỉ nhận JPEG, PNG, WebP theo nội dung thật, tối đa 8 MB và 12,5 triệu điểm ảnh. Mỗi lúc chỉ
  giải mã một ảnh: loại tốn nhất (WebP) cần thêm 190 tới 260 MB, trong khi cả app chỉ có 512 MB.
  App vẽ lại thành WebP vuông 384 điểm; file gốc và dữ liệu kèm theo không được giữ.
- Trình duyệt cắt ảnh trước khi gửi. Máy chủ vẫn kiểm tra lại từ đầu, và tự cắt phần giữa khi không có
  JavaScript.
- Chỉ chủ tài khoản tải được ảnh, kể cả admin cũng không (ADR-0035 mở thêm cho bạn bè và người cùng cuộc trò
  chuyện). Địa chỉ ảnh chứa mã SHA-256 của ảnh, nên trình
  duyệt nhớ ảnh lâu được mà đổi ảnh vẫn thấy ngay.
- Thêm thư viện Pillow để giải mã và vẽ lại ảnh.

## Phương án đã cân nhắc

- Ổ đĩa của máy chủ: mất ảnh khi deploy, trừ khi trả tiền cho ổ đĩa riêng.
- Kho file như S3 hay Cloudflare R2: hợp khi có nhiều ảnh, nhưng thêm một dịch vụ, một bộ khóa và một
  đường xóa dữ liệu phải lo.
- Gravatar: gửi mã của email người dùng ra dịch vụ ngoài.

## Hệ quả

- Backup database có luôn ảnh. Ảnh thường chỉ vài chục KB nên chưa đáng kể so với dung lượng của Neon.
- Cần cập nhật Pillow khi có bản vá bảo mật, vì nó đọc file do người lạ gửi.
- Sau này app cho lưu nhiều ảnh (ví dụ hóa đơn) thì nên chuyển sang kho file và viết ADR mới.
