# ADR-0014: Giới hạn đăng nhập theo IP và theo tài khoản, nhận ra thiết bị quen

- Trạng thái: Đề xuất
- Ngày: 2026-12-23

## Bối cảnh

App công khai trên Internet. Trước đây chỉ giới hạn 5 lần sai mỗi IP trong 15 phút, đếm trong bộ nhớ:
kẻ có nhiều IP vẫn dò tiếp được một tài khoản, và bộ đếm mất mỗi lần app ngủ. Nếu chỉ thêm giới hạn theo
tài khoản thì lại sinh lỗi khác: ai biết email cũng khóa được chủ tài khoản ra ngoài, kể cả admin.

## Quyết định

Mỗi lần thử mật khẩu được đếm trong cửa sổ 15 phút:

| Đếm theo | Số lần thử |
|---|---|
| IP | 5 |
| Email, từ thiết bị lạ | 10, cộng dồn mọi IP |
| Email, từ thiết bị từng đăng nhập đúng | 5, tính riêng |

- Đăng nhập đúng thì trình duyệt nhận cookie `stoa_known_device`, là HMAC của email ký bằng
  `STOA_SECRET_KEY`. Cookie không đăng nhập được, chỉ cho thiết bị đó dùng bộ đếm riêng.
- IP đã hết lượt thì lần thử không tính vào email, nên một IP không tự mình chặn được một tài khoản.
- Cửa sổ tính từ lần thử đầu tiên và không dài thêm khi thử tiếp.
- Đếm trước khi kiểm tra mật khẩu, bằng một câu upsert. Đếm sau thì nhiều yêu cầu gửi cùng lúc đều lọt.
- Email nào cũng được đếm, không tra xem có tài khoản hay không, nên thông báo không để lộ ai có tài khoản.
- Database chỉ giữ HMAC của IP và email. Bộ đếm hết hạn được dọn ở lần thử kế tiếp.

## Phương án đã cân nhắc

- Khóa tài khoản đến khi admin mở: người lạ khóa được mọi người, kể cả admin.
- Nhớ IP quen thay cho cookie: IP của điện thoại đổi liên tục.
- Bắt chờ lâu dần sau mỗi lần sai: chủ tài khoản vẫn phải chờ theo số lần sai của kẻ dò.
- Redis: thêm một dịch vụ phải trả tiền, trong khi số lần đăng nhập rất ít.

## Hệ quả

- Từ thiết bị lạ, mỗi tài khoản bị thử nhiều nhất 960 mật khẩu mỗi ngày.
- Khi tài khoản đang bị dò, chủ tài khoản không đăng nhập được trên thiết bị mới hoặc trình duyệt đã xóa
  cookie cho tới khi kẻ dò dừng. Phiên đang mở không bị ảnh hưởng.
- Một trình duyệt chỉ được nhớ là quen với tài khoản đăng nhập gần nhất.
- Mỗi lần đăng nhập thêm vài câu lệnh database.
