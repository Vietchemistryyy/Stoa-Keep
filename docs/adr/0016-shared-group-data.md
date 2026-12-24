# ADR-0016: Dữ liệu dùng chung của nhóm và cách cập nhật tin nhắn

- Trạng thái: Đề xuất
- Ngày: 2026-12-23

## Bối cảnh

Tới nay mỗi dòng dữ liệu chỉ chủ của nó đọc được (ADR-0007). Nhóm chat là dữ liệu đầu tiên nhiều người cùng
đọc. Tin mới phải hiện sau vài giây, trong khi Render Free chỉ có 0,1 CPU và Neon Free có 100 CU-giờ mỗi
tháng: ở mức máy nhỏ nhất, database thức suốt thì hết giờ sau khoảng 17 ngày.

## Quyết định

Quyền truy cập:

- Quyền đọc nhóm đi theo bảng `group_membership`. Mọi hàm service nhận `user_id` của người đang thao tác và
  kiểm tra họ ở trong nhóm. Người ngoài, người đã rời đi và admin đều nhận 404. Thành viên làm việc chỉ dành
  cho trưởng nhóm thì nhận 403, vì họ đã biết nhóm tồn tại.
- Trưởng nhóm là người vào sớm nhất trong số đang ở lại, trừ khi vai trò đã được trao (ADR-0030). Trưởng nhóm rời
  đi hay bị xóa tài khoản thì nhóm vẫn luôn có người quản lý.
- `group_message.user_id` là người gửi. Xóa tài khoản thì tin của họ mất theo, đúng như ADR-0007. Rời nhóm
  thì tin ở lại. Người mới vào đọc được tin cũ tới đâu là do trưởng nhóm chọn (ADR-0021).
- Trong nhóm, mọi người thấy tên hiển thị của nhau, chưa đặt tên thì là phần trước @ của email. Ảnh đại diện
  vẫn chỉ chủ tài khoản xem được (ADR-0012).

Cập nhật tin nhắn:

- Mỗi thay đổi (gửi, xóa) tăng `user_group.last_revision` trong lúc khóa dòng của nhóm. Trình duyệt nhớ số
  cuối cùng và hỏi "sau số đó có gì mới". Không có gì thì máy chủ trả 204 sau hai truy vấn, không dựng HTML.
- Trình duyệt hỏi mỗi 4 giây khi trang đang được dùng, mỗi 20 giây sau 2 phút không ai đụng tới, và dừng sau
  10 phút hoặc khi thẻ bị ẩn, để Render và Neon ngủ được.

## Phương án đã cân nhắc

- WebSocket hoặc Server-Sent Events: tin tới ngay, nhưng phải giữ kết nối cho từng người, tự nối lại, và cần
  kênh báo tin riêng khi chạy nhiều process. Xét lại khi có nhiều nhóm hoạt động cùng lúc.
- Hỏi theo `id` của tin cuối: đơn giản hơn nhưng không biết tin nào bị xóa, và có thể sót tin khi hai người
  gửi cùng lúc, vì `id` nhỏ hơn có thể được commit sau.
- Dịch vụ chat bên ngoài: nội dung riêng tư đi ra khỏi app.

## Hệ quả

- Tin tới chậm tối đa khoảng 4 giây.
- Tin không được mã hóa đầu cuối. Nội dung tin được mã hóa trước khi lưu, nên chỉ vào được database thì không đọc
  được (ADR-0031).
- Nhóm mà mọi thành viên đều bị xóa tài khoản thì còn lại một dòng tên nhóm không ai mở được.
- Row-Level Security mà ADR-0007 dự định vẫn chưa làm; khi làm phải tính cả quyền theo nhóm.
