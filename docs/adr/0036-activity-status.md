# ADR-0036: Trạng thái hoạt động tính từ lần dùng app gần nhất

- Trạng thái: Đề xuất
- Ngày: 2026-12-25

## Bối cảnh

Người dùng muốn biết người khác có đang hoạt động không, như Messenger hay Teams. App không giữ kết nối nào với
trình duyệt và không được giữ máy chủ, database miễn phí thức chỉ để cập nhật trạng thái (ADR-0003, ADR-0020).
Cột `user.last_active_at` đã có, nhưng mỗi 5 phút mới ghi một lần.

## Quyết định

- Trang đang được dùng báo cho máy chủ (`POST /activity`) khi mở, khi quay lại thẻ và mỗi phút. Thẻ bị ẩn hoặc 5 phút
  không ai đụng tới thì thôi báo. Đây là chỗ duy nhất ghi `last_active_at`, ngoài lúc đăng nhập: các lần trang tự
  hỏi thông báo hay tin mới không tính, vì thẻ bỏ quên vẫn hỏi (ADR-0035).
- Dưới 3 phút là "Đang hoạt động", sau đó là "Hoạt động 5 phút trước", quá một ngày thì không ghi gì.
- Báo xong thì trang chat lấy lại trạng thái của mọi người.
- Lần ghi này không đổi mã thay đổi của ADR-0035. Nếu đổi thì mỗi phút mọi trang đang mở lại hỏi chuông, và database
  không bao giờ được ngủ.
- Bạn bè và người ở cùng nhóm hoặc chat riêng thấy trạng thái của nhau, cùng nhóm người thấy ảnh đại diện
  (ADR-0038). Tài khoản bị khóa không có trạng thái.

- Mỗi người tự ẩn được trạng thái của mình ở trang Hồ sơ (`user.shows_activity_status`, mặc định là hiện). Đã ẩn thì
  cũng không thấy trạng thái của người khác, như Messenger. Máy chủ vẫn ghi `last_active_at` cho trang quản trị.

## Phương án khác

- WebSocket hoặc Server-Sent Events: biết ngay khi ai vào hay rời, nhưng giữ máy chủ thức.
- Trình duyệt báo khi đóng trang: tín hiệu này hay bị mất trên điện thoại, nên vẫn cần mốc thời gian.

## Hệ quả

- Trạng thái trễ: người vừa đóng trang còn hiện đang hoạt động tối đa khoảng 4 phút, người rời máy mà để trang mở thì
  khoảng 9 phút.
- Mỗi người đang dùng app tốn một lệnh ghi mỗi phút.
- Trang để yên quá 5 phút thì trạng thái trên đó đứng lại, chạm vào là cập nhật.
- Không có JavaScript thì chỉ lúc đăng nhập được tính.
- Ai cũng mở được chat riêng với người khác, nên ai cũng xem được trạng thái của người mình tìm thấy. Ai không
  muốn thì tự ẩn.
