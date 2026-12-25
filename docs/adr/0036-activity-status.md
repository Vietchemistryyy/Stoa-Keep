# ADR-0036: Trạng thái hoạt động tính từ lần dùng app gần nhất

- Trạng thái: Đề xuất
- Ngày: 2026-12-25

## Bối cảnh

Người dùng muốn biết người khác có đang hoạt động không, như Messenger hay Teams. App không giữ kết nối nào với
trình duyệt và không được giữ máy chủ, database miễn phí thức chỉ để cập nhật trạng thái (ADR-0003, ADR-0020).
Cột `user.last_active_at` đã có, nhưng mỗi 5 phút mới ghi một lần.

## Quyết định

- Không lưu thêm gì. `last_active_at` được ghi lại khi đã cũ hơn 50 giây. Dưới 3 phút là "Đang hoạt động", sau đó
  là "Hoạt động 5 phút trước", quá một ngày thì không ghi gì.
- Hạn của phiên đăng nhập vẫn dời mỗi 5 phút như cũ.
- Trang đang mở làm mới trạng thái khoảng mỗi phút, đi theo nhịp hỏi của chuông thông báo, nên cũng dừng khi không
  ai dùng trang trong 10 phút.
- Bạn bè và người ở cùng nhóm hoặc chat riêng thấy trạng thái của nhau, cùng nhóm người thấy ảnh đại diện
  (ADR-0038). Tài khoản bị khóa không có trạng thái.

## Phương án khác

- WebSocket hoặc Server-Sent Events: biết ngay khi ai vào hay rời, nhưng giữ máy chủ thức.
- Trình duyệt báo khi đóng trang: tín hiệu này hay bị mất trên điện thoại, nên vẫn cần mốc thời gian.

## Hệ quả

- Trạng thái trễ: người vừa rời đi còn hiện đang hoạt động tối đa khoảng 4 phút.
- Mỗi người đang dùng app tốn một lệnh ghi mỗi phút. Các lần hỏi vốn đã đọc database nên không làm nó thức thêm.
- "Hoạt động" nghĩa là trang còn mở và còn hỏi máy chủ. Rời máy mà để trang mở thì vẫn hiện thêm khoảng 10 phút;
  cửa sổ chat riêng để mở thì tới 2 giờ (ADR-0026).
- Ai cũng mở được chat riêng với người khác, nên ai cũng xem được trạng thái của người mình tìm thấy. Chưa có nút
  ẩn trạng thái.
