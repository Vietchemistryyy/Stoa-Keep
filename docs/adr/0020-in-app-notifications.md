# ADR-0020: Thông báo trong app tính từ dữ liệu có sẵn, trình duyệt tự hỏi lại

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

Người dùng không biết nhóm có tin mới nếu không tự mở trang nhóm, và admin không biết có góp ý mới. Sau này
sẽ có thêm loại khác, ví dụ báo có giao diện mới. App chạy trên Render Free và Neon Free, nên không được giữ
máy chủ và database thức chỉ để hỏi thông báo (ADR-0003, ADR-0016).

## Quyết định

- Không có bảng thông báo. Mỗi module đăng ký một hàm tính thông báo từ dữ liệu của mình
  (`core/notifications.py`), cùng cách với thẻ trang chủ. Tin nhóm chưa đọc lấy từ
  `group_membership.last_read_revision`, góp ý đang chờ lấy từ `feedback_message.handled_at`.
- Thông báo hết khi việc đó đã xong: đọc tin, hoặc đánh dấu góp ý đã xử lý. Không có nút "đã đọc".
- Số trên chuông được tính khi dựng trang, sau khi trang đã đánh dấu tin là đã đọc.
- Trang đang mở hỏi lại mỗi 20 giây khi có người dùng, mỗi 60 giây sau 2 phút không ai đụng tới, và dừng sau 10
  phút hoặc khi thẻ bị ẩn. Không có gì đổi thì máy chủ trả 204, không dựng HTML.
- Đây là chỗ duy nhất hỏi định kỳ cho các trang ngoài cuộc trò chuyện đang mở. Phần khác cần số tin chưa đọc
  thì nghe sự kiện `notifications-updated`.

## Phương án đã cân nhắc

- Bảng `notification` ghi một dòng cho mỗi người mỗi khi có việc mới: có lịch sử và nút "đã đọc", nhưng một
  tin trong nhóm 30 người thành 29 dòng, phải dọn định kỳ, và số có thể lệch với số tin chưa đọc thật.
- Web Push: báo được cả khi không mở app, nhưng cần service worker, khóa riêng và người dùng cho phép. Xét lại
  khi người dùng cần được báo lúc không mở app.
- Server-Sent Events: giữ kết nối nên Render và Neon không ngủ được, như đã nêu ở ADR-0016.

## Hệ quả

- Thêm loại thông báo mới chỉ cần viết một hàm và đăng ký. Loại không có sẵn trạng thái "đã xem", như báo giao
  diện mới, thì module của nó phải tự lưu ai đã xem.
- Mỗi lần mở trang tốn thêm một tới hai truy vấn nhỏ.
- Thẻ đang bị ẩn hoặc app không mở thì không có thông báo nào; quay lại thẻ là số được cập nhật ngay.
- Vừa mở app, hoặc quay lại sau ít nhất 5 phút, thì các cuộc trò chuyện có tin bị bỏ lỡ được gom vào một thẻ, ở lại
  tới khi đóng hoặc đã đọc. Cuộc trò chuyện đang tắt chuông và lúc tạm im thì không nhắc.
- Mở cuộc trò chuyện là các tin được tính đã đọc ngay, nên tin bị bỏ lỡ đầu tiên phải lấy trước lúc đó. Tải lại trang thì
  không còn nút nhảy tới tin bị bỏ lỡ.
- Góp ý đã đọc nhưng chưa đánh dấu xử lý vẫn còn trên chuông của admin.
