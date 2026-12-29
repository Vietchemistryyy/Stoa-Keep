# Architecture Decision Records (ADR)

Mỗi quyết định kỹ thuật quan trọng được ghi thành một file ngắn: bối cảnh, quyết định, hệ quả.
Khi đổi ý, viết ADR mới thay thế ADR cũ (ghi "Thay thế bởi ADR-xxxx"), không sửa lịch sử.

Tên file: số thứ tự 4 chữ số (để xếp theo thời gian) + chủ đề, ví dụ `0001-tech-stack.md`.

| ADR | Chủ đề | Trạng thái |
|---|---|---|
| [0001](0001-tech-stack.md) | Stack công nghệ | Chấp nhận |
| [0002](0002-environments-and-deployment.md) | Ba môi trường, CI/CD và rollback | Chấp nhận, một phần thay thế bởi 0013 |
| [0003](0003-free-hosting-first-month.md) | Host miễn phí trên Render + Neon trong tháng đầu | Chấp nhận |
| [0004](0004-module-structure-and-ai-layer.md) | Cấu trúc theo lớp và module AI dùng chung | Chấp nhận |
| [0005](0005-money-storage.md) | Lưu tiền bằng số nguyên theo đơn vị nhỏ nhất | Đề xuất |
| [0006](0006-time-and-logical-day.md) | Ba loại thời gian và ngày logic | Đề xuất |
| [0007](0007-data-ownership-and-identifiers.md) | Mọi dữ liệu thuộc về một user, khóa chính bigint | Đề xuất |
| [0008](0008-recurring-events.md) | Sự kiện lặp lưu bằng quy tắc RRULE, tính khi đọc | Đề xuất |
| [0009](0009-daily-review-composition.md) | Trang tổng kết ghép các mục do module tự đăng ký | Đề xuất |
| [0010](0010-account-administration.md) | Quyền của admin với tài khoản người khác | Đề xuất |
| [0011](0011-scene-themes.md) | Cảnh nền theo mùa và ngày lễ, tự tính âm lịch | Đề xuất |
| [0012](0012-avatar-storage.md) | Lưu ảnh đại diện trong database, mã hóa lại khi nhận | Đề xuất |
| [0013](0013-staging-auto-deploy.md) | Merge vào `main` tự lên staging, production tách riêng | Đề xuất |
| [0014](0014-login-attempt-limits.md) | Giới hạn đăng nhập theo IP và theo tài khoản, nhận ra thiết bị quen | Đề xuất |
| [0016](0016-shared-group-data.md) | Dữ liệu dùng chung của nhóm và cách cập nhật tin nhắn | Đề xuất |
| [0017](0017-group-image-storage.md) | Lưu ảnh và GIF của nhóm trong database, có mức trần | Đề xuất |
| [0018](0018-group-expenses.md) | Chi tiêu nhóm chia đều, số nợ tính từ phần chia | Đề xuất, một phần thay thế bởi 0047 |
| [0019](0019-email-delivery-and-signup-verification.md) | Gửi thư qua Brevo, xác minh email bằng mã 6 số | Đề xuất |
| [0020](0020-in-app-notifications.md) | Thông báo trong app tính từ dữ liệu có sẵn, trình duyệt tự hỏi lại | Đề xuất, nhịp hỏi thay thế bởi 0035 |
| [0021](0021-people-search-and-shared-history.md) | Tìm người trong app và lịch sử chat được chia sẻ | Đề xuất |
| [0022](0022-direct-chats-favorites-and-pins.md) | Chat riêng là nhóm hai người; yêu thích và ghim tin | Đề xuất |
| [0023](0023-reflection-search.md) | Tìm bài suy ngẫm bằng cách so chữ trong Python | Đề xuất |
| [0024](0024-personal-data-export.md) | Phần dữ liệu nào thuộc về người xuất, cách tạo file | Đề xuất |
| [0025](0025-personal-appearance.md) | Giao diện tự chọn, chế độ tối và chủ đề của admin | Đề xuất |
| [0026](0026-detached-chat-window.md) | Chat tách khỏi trang bằng cửa sổ bật lên | Đề xuất |
| [0027](0027-web-push-notifications.md) | Thông báo ngoài trang bằng Web Push | Đề xuất |
| [0028](0028-group-activity-lines.md) | Dòng báo trong cuộc trò chuyện là tin nhắn có loại | Đề xuất |
| [0029](0029-group-mentions.md) | Nhắc tên bằng chữ thường, máy chủ tìm người lúc gửi | Đề xuất |
| [0030](0030-group-lead-transfer.md) | Trao vai trò trưởng nhóm bằng một cột, không trao thì theo thứ tự vào | Đề xuất |
| [0031](0031-message-encryption-at-rest.md) | Mã hóa tin nhắn trước khi lưu, khóa để ngoài database | Đề xuất |
| [0032](0032-password-reset-by-email.md) | Đặt lại mật khẩu bằng mã qua email, chỉ khi email đã xác minh | Đề xuất |
| [0033](0033-google-sign-in.md) | Đăng nhập bằng Google, khi nào được tự nối với tài khoản có sẵn | Đề xuất |
| [0034](0034-friendships.md) | Kết bạn là một dòng cho mỗi cặp, không phải điều kiện để nhắn riêng | Đề xuất |
| [0035](0035-notification-change-marker.md) | Trang hỏi mã thay đổi trước, có thay đổi mới đọc database | Đề xuất |
| [0036](0036-activity-status.md) | Trạng thái hoạt động tính từ lần dùng app gần nhất, ai được thấy | Đề xuất |
| [0037](0037-link-previews.md) | Thẻ xem trước của link do máy chủ tải, chặn địa chỉ nội bộ | Đề xuất |
| [0038](0038-avatars-in-chat.md) | Bạn bè và người cùng cuộc trò chuyện thấy ảnh đại diện, app nhớ cuộc mở gần nhất | Đề xuất |
| [0039](0039-seen-messages.md) | Ai đã xem tin tính từ vị trí đọc có sẵn, gộp ở tin cuối mỗi người đã xem | Đề xuất |
| [0040](0040-shared-emoji-library.md) | Emoji người dùng thêm là kho chung của cả app | Đề xuất |
| [0041](0041-message-edits-and-forwards.md) | Sửa tin thì bỏ nội dung cũ, chuyển tiếp là một bản chép không nêu người viết gốc | Đề xuất |
| [0042](0042-on-device-translation.md) | Dịch tin bằng bộ dịch có sẵn trong trình duyệt | Chấp nhận |
| [0045](0045-timed-mute.md) | Tắt thông báo có giờ hết, so giờ lúc gửi thay vì chạy việc đúng giờ | Đề xuất |
| [0046](0046-people-search-by-email.md) | Tìm người bằng phần đầu của email là chính, tên hiển thị là phụ | Đề xuất |
| [0047](0047-group-bills-in-chat.md) | Hóa đơn nhóm được ghim trong chat, số nợ tính theo từng cặp người | Đề xuất |
| [0048](0048-one-line-expense-entry.md) | Ghi khoản chi bằng một dòng, tách bằng quy tắc thay vì AI | Đề xuất |
| [0049](0049-bank-transfer-details.md) | Tài khoản nhận tiền, tự tạo mã VietQR, mở app ngân hàng bằng link của VietQR | Đề xuất |
| [0050](0050-personal-data-encryption.md) | Mã hóa nhật ký, chi tiêu và lịch cá nhân, đổi dần để không gián đoạn | Đề xuất |
| [0051](0051-blocking-people.md) | Chặn người dùng chỉ có hiệu lực giữa hai người, không đụng tới nhóm chung | Đề xuất |
| [0053](0053-received-payment-confirmation.md) | Người nhận xác nhận số thực nhận thay vì nối với ngân hàng | Đề xuất |
