# ADR-0033: Đăng nhập bằng Google bên cạnh email và mật khẩu

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

Người dùng muốn vào app bằng tài khoản Google. ADR-0019 đã loại phương án chỉ dùng Google, nên đây là cách vào
thứ hai, không thay cách cũ.

Chỗ dễ sai nhất là email Google trùng với một tài khoản có sẵn. Tài khoản có từ trước ADR-0019 chưa xác minh email,
nên có thể do người khác lập. Tự nối thì chủ thật của email và người lập tài khoản dùng chung một tài khoản.

## Quyết định

- Dùng OpenID Connect, kiểu authorization code, kèm `state`, `nonce` và PKCE. Chỉ xin quyền `openid email`.
- Nhận ra người dùng bằng `sub`, mã cố định của tài khoản Google, lưu ở `user.google_subject`. Không nhận ra bằng
  email, vì email đổi chủ được.
- Lần đầu dùng Google:

| Email Google | Việc app làm |
|---|---|
| Chưa có tài khoản, đăng ký đang mở | Tạo tài khoản, coi như email đã xác minh |
| Chưa có tài khoản, đăng ký đang đóng | Từ chối |
| Có tài khoản đã xác minh email, và Google quản lý hộp thư đó | Nối rồi đăng nhập |
| Có tài khoản, thiếu một trong hai điều trên | Hỏi mật khẩu Stoa Keep một lần rồi mới nối |

- Google quản lý hộp thư khi email có đuôi `@gmail.com` hoặc ID token có `hd` (Google Workspace). Tài khoản Google
  lập bằng email nơi khác chỉ được xác minh một lần lúc lập.
- Tài khoản tạo bằng Google có `password_hash` là chuỗi rỗng, không khớp mật khẩu nào.
- Phần cần nhớ giữa các bước nằm trong cookie mã hóa bằng khóa lấy từ `STOA_SECRET_KEY`, sống 10 phút.
- Không kiểm tra chữ ký của ID token, vì token nhận thẳng từ Google qua HTTPS. Vẫn kiểm tra nơi cấp, app nhận,
  hạn dùng và `nonce`.
- Hai biến `STOA_GOOGLE_CLIENT_ID` và `STOA_GOOGLE_CLIENT_SECRET` để trống thì không hiện nút.

## Phương án đã cân nhắc

- Luôn tự nối khi trùng email: tiện hơn, nhưng mở đường chiếm tài khoản như ở phần bối cảnh.
- Nút Google chạy bằng JavaScript của Google: phải nới Content-Security-Policy cho script từ ngoài.
- Thư viện Authlib: làm được nhiều nhà cung cấp, nhưng ở đây chỉ cần hai lần gọi HTTP.
- Cho `password_hash` nhận NULL: bản cũ sẽ lỗi khi gặp tài khoản đó nếu phải rollback, và không lùi migration được.

## Hệ quả

- Google biết ai đăng nhập vào app và lúc nào. App chỉ nhận email và mã tài khoản, không giữ token của Google.
- Tài khoản tạo bằng Google chưa đổi được mật khẩu ở `/password`, và nếu là admin thì chưa làm được thao tác đòi
  nhập lại mật khẩu. Muốn có mật khẩu thì nhờ admin khác đặt mật khẩu tạm, hoặc đặt lại mật khẩu qua email khi có.
- Đổi mật khẩu không gỡ Google. Chưa có chỗ gỡ nối, và chưa nối được tài khoản Google có email khác.
- Google chỉ cho mở app cho mọi người khi có link trang chủ, quyền riêng tư và điều khoản. App có `/privacy` và
  `/terms`; đổi cách lưu hay gửi dữ liệu thì phải sửa `/privacy` theo.
- Đổi `STOA_SECRET_KEY` chỉ làm hỏng những lần đăng nhập Google đang dở.
