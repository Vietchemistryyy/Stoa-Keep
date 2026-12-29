# ADR-0050: Mã hóa nhật ký, chi tiêu và lịch cá nhân, đổi dần để không gián đoạn

- Trạng thái: Đề xuất
- Ngày: 2026-12-29

## Bối cảnh

ADR-0031 mới chỉ mã hóa tin nhắn. Bài suy ngẫm, khoản chi, việc cần làm và lịch vẫn là chữ thường trong database. Khóa đã
được bật trên server, nên khác với lần trước, bản mới lên là mã hóa ngay.

## Quyết định

- Dùng lại khóa `STOA_MESSAGE_ENCRYPTION_KEY` và kiểu cột `EncryptedText`. Không thêm biến mới. Tên biến giữ nguyên dù
  không còn riêng cho tin nhắn, vì đổi tên trên server dễ làm mất khóa.

| Dữ liệu | Mã hóa |
|---|---|
| Bốn ô chữ của bài suy ngẫm | Có |
| Ghi chú khoản chi, tên danh mục | Có |
| Tên và ghi chú việc cần làm, tên sự kiện, tên riêng của một lần lặp | Có |
| Số tiền, mức tâm trạng | Có, từ bản thứ hai, xem bên dưới |
| Ngày, giờ, loại tiền, trạng thái, quy tắc lặp, hình của danh mục | Không, vì cần lọc và sắp xếp bằng SQL |
| Chi tiêu nhóm, góp ý | Không |

- **Chữ cũ được mã hóa từ lần khởi động thứ hai.** Khi bản mới khởi động, bản cũ còn nhận người dùng khoảng một phút.
  Mã hóa ngay thì họ thấy chuỗi `encrypted:v1:...` trong ô nhật ký và có thể tự lưu đè. `stoa-keep migrate` thấy vừa có
  migration mới thì để tới lần sau. App ngủ sau 15 phút không ai dùng nên lần sau tới sớm.
- **Số tiền và tâm trạng đổi trong hai bản.** Cột số phải thành cột chữ mới chứa được chuỗi mã hóa. Bản đầu đọc được cả
  hai kiểu, bản thứ hai mới đổi cột và mã hóa (migration `0048`), nên lúc chuyển bản và khi rollback một bản không bị lỗi.
- Số tiền phải lớn hơn 0 và tâm trạng từ 1 đến 5 trước đây do `CHECK` giữ, nay do kiểu cột `EncryptedInteger` kiểm tra khi
  ghi, nên code nào ghi qua model cũng không bỏ qua được. Câu SQL viết tay thì không còn được chặn.
- Sai khóa thì số không có giá trị thay thế: trang nào cần số đó trả 503, gồm cả trang chủ, thay vì hiện tổng tiền sai.
- Tên danh mục không còn ràng buộc `UNIQUE`, vì cùng một tên mỗi lần mã hóa ra một chuỗi khác. Service vẫn kiểm tra
  trùng, và khóa danh mục "Khác" của user để hai yêu cầu cùng lúc phải lần lượt.
- Khi sai khóa, ô nào còn nguyên câu "[Không giải mã được nội dung này]" thì app từ chối lưu và trả 503, vì form gửi lại
  cả những ô không sửa.

## Phương án đã cân nhắc

- Mỗi người một khóa suy từ mật khẩu: chủ dự án cũng không đọc được, nhưng quên mật khẩu là mất hết, và đăng nhập
  bằng Google không có mật khẩu để suy khóa.
- Giữ `UNIQUE` bằng một cột HMAC của tên: thêm cột và thêm một khóa chỉ để chặn hai yêu cầu trùng lúc.

## Hệ quả

- Mất khóa là mất cả nhật ký, ghi chú và lịch, không chỉ tin nhắn. Người có cả khóa lẫn database vẫn đọc được.
- Không tính tổng tiền bằng SQL được; app vốn cộng bằng `Money` trong Python.
- Lùi migration `0046` hoặc `0048` phải có khóa để trả về chữ thường; thiếu khóa thì lệnh dừng và không đổi gì.
- Quay lại image trước ADR này thì các ô đã mã hóa hiện thành `encrypted:v1:...`; không được sửa chúng ở bản cũ.
- Giải mã tốn khoảng 2 micro giây mỗi ghi chú và 5 micro giây mỗi ô 300 chữ trên máy phát triển, nên tìm kiếm và thống
  kê trong Python không chậm đi đáng kể.
