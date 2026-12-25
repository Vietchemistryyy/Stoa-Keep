# ADR-0040: Emoji người dùng thêm là kho chung của cả app

- Trạng thái: Đề xuất
- Ngày: 2026-12-25

## Bối cảnh

Emoji tự thêm nằm trong từng nhóm, nên không dùng được ở chat riêng hay nhóm khác. Người dùng muốn emoji đã thêm là của
cả hệ thống, sau này ai cũng dùng được (#205).

## Quyết định

- App dùng bảng `shared_emoji` thay cho `group_emoji`, không gắn với nhóm nào. Tên là duy nhất trong cả kho. Ai đăng nhập cũng xem,
  dùng và thêm được, mỗi người tối đa 50 emoji.
- Chỉ người thêm và quản trị viên xóa được. Trưởng nhóm không còn quyền này, vì xóa là mất ở mọi cuộc trò chuyện.
- Xóa tài khoản thì emoji ở lại và `added_by` thành trống. Đây là ngoại lệ của ADR-0007, vì người khác đang dùng emoji
  đó trong tin của họ. Trang Quyền riêng tư nói rõ điều này.
- App không cho người dùng khác biết ai đã thêm một emoji.
- Lúc gộp, hai nhóm trùng tên thì hình thêm trước giữ tên, hình sau thành `tên-2`. Trùng cả hình thì gộp làm một. Tin,
  dòng báo và cảm xúc cũ của nhóm bị đổi tên được sửa theo, nên vẫn hiện đúng hình.
- Thêm hay xóa emoji không còn tạo dòng báo trong nhóm. Dòng báo cũ vẫn đọc được.

## Phương án đã cân nhắc

- Giữ emoji theo nhóm và cho dùng emoji của mọi nhóm mình tham gia: trong chat riêng, người kia có thể không xem được
  emoji mình gửi.
- Chỉ đổi tên khi trùng, không sửa tin cũ: đơn giản hơn, nhưng tin cũ sẽ hiện hình của nhóm khác.

## Hệ quả

- Emoji không hợp với một nhóm vẫn hiện ở nhóm đó; quản trị viên là người dọn kho.
- Migration phải đọc được tin đã mã hóa, nên cần `STOA_MESSAGE_ENCRYPTION_KEY` như khi chạy app.
- Bảng `group_emoji` còn giữ để bản app trước chạy được khi rollback (ADR-0002), và được xóa ở một migration sau. Tới lúc
  đó, emoji xóa khỏi kho vẫn còn bản cũ trong bảng này.
