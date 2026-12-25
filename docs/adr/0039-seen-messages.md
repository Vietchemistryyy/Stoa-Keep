# ADR-0039: Ai đã xem tin tính từ vị trí đọc có sẵn, gộp ở tin cuối mỗi người đã xem

- Trạng thái: Đề xuất
- Ngày: 2026-12-25

## Bối cảnh

Người dùng muốn biết ai đã xem tin (#187), nhưng nhóm có tới 30 người nên không thể liệt kê ở từng tin. App đã lưu mỗi
người đọc tới đâu (`group_membership.last_read_revision`) để đếm tin chưa đọc.

## Quyết định

- Mỗi người hiện một lần, bằng ảnh nhỏ dưới tin cuối họ đã xem. Mỗi chỗ tối đa ba ảnh, còn lại là "+12"; bấm vào thì
  thấy đủ tên. Không hiện một người dưới tin của chính họ.
- Không có bảng hay cột mới. Người chưa có `last_opened_at` thì bỏ qua, vì lúc được thêm vào nhóm vị trí đọc của họ đã
  được đặt ở tin mới nhất dù họ chưa mở.
- Tin mà người xem hoặc người đã xem không được chia sẻ thì không tính.
- Lượt xem không làm tăng `last_revision` của nhóm. Trình duyệt gửi kèm tổng vị trí đọc của những người khác; tổng đổi
  thì máy chủ trả riêng các cụm ảnh, không đụng danh sách tin.

## Phương án đã cân nhắc

- Một dòng cho mỗi người ở mỗi tin: biết được giờ xem, nhưng nhóm 30 người thì một tin sinh 29 dòng, trong khi database
  miễn phí có hạn.
- Tăng `last_revision` mỗi lần có người xem: dùng lại được cách báo tin mới, nhưng mỗi lượt xem lại khóa dòng của nhóm và
  bị tính như có tin mới.
- Cho tắt "đã xem" như WhatsApp: chưa ai cần, thêm sau được bằng một cột ở `user`.

## Hệ quả

- Chỉ biết đã xem tới đâu, không biết lúc nào.
- Ai chưa mở lại cuộc trò chuyện từ khi có `last_opened_at` thì chưa hiện, dù trước đó đã đọc.
- Khung chat đang mở mà trang bị che hoặc thu nhỏ thì không hỏi tin mới, nên không bị tính là đã xem.
