# ADR-0019: Gửi thư qua Brevo, xác minh email bằng mã 6 số

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

Trang đăng ký nhận mọi chuỗi có dạng email, nên có tài khoản dùng email không có thật. App cũng cần liên lạc
với người dùng: thư chào mừng ngay bây giờ, sau này là thư dịp lễ, nhắc nhở và đặt lại mật khẩu.

App chạy trên Render Free và chưa có tên miền riêng. Render Free
[chặn cổng 25, 465 và 587](https://render.com/changelog/free-web-services-will-no-longer-allow-outbound-traffic-to-smtp-ports),
nên không gửi được bằng SMTP của Gmail.

## Quyết định

- Đăng ký xong form thì app gửi mã 6 số tới email. Tài khoản chỉ được tạo khi nhập đúng mã. Trong lúc chờ,
  thông tin nằm ở bảng `pending_signup`, không nằm ở `user`.
- Phải có cả mã lẫn cookie của trình duyệt đã đăng ký. Người gõ email của người khác không chiếm được email đó.
- Mã sống 15 phút và cho nhập sai 5 lần. Mỗi email nhận tối đa 5 mã mỗi giờ, hai lần gửi lại cách nhau một phút.
  Lần đăng ký bỏ dở hết tác dụng sau một giờ và bị xóa ở lần đăng ký kế tiếp.
- Database chỉ giữ HMAC của mã và SHA-256 của token trong cookie.
- Gửi thư qua API HTTPS của Brevo, trong `core/email.py`. Brevo cho xác minh một địa chỉ gửi riêng lẻ, không cần
  tên miền. Đổi nhà cung cấp thì chỉ sửa file này.
- Cột `user.email_verified_at` cho biết email nào đã được chứng minh là có thật. Tài khoản có từ trước để trống
  và đăng nhập như cũ.
- Chưa đặt `STOA_EMAIL_API_KEY` thì đăng ký không cần mã, để chạy được trên máy local. Đã đặt mà thư không gửi
  được thì báo lỗi, không tạo tài khoản.

## Phương án đã cân nhắc

- Chỉ đăng nhập bằng Google: loại người không dùng Google, và vẫn phải có dịch vụ gửi thư cho thư chào mừng.
- Tạo tài khoản ngay rồi khóa tới khi xác minh: bảng `user` vẫn đầy email giả, và người lạ giữ chỗ được email của
  người khác.
- Đường dẫn xác minh thay cho mã: mở thư trên điện thoại thì tài khoản lại đăng nhập ở điện thoại thay vì máy
  đang đăng ký, và một số hộp thư tự mở đường dẫn để quét.
- Gmail API: phải tạo dự án Google Cloud và xin quyền gửi thư thay một tài khoản Gmail.

## Hệ quả

- Brevo giữ email người nhận và nội dung thư đã gửi. Không đưa chi tiêu hay nhật ký vào thư.
- Chưa có tên miền thì Brevo
  [thay địa chỉ gửi bằng địa chỉ của họ](https://help.brevo.com/hc/en-us/articles/14925263522578-Prepare-for-Gmail-and-Yahoo-s-new-sender-requirements),
  và thư dễ vào mục Thư rác hơn. Có tên miền riêng thì xác thực tên miền đó trên Brevo, không phải sửa code.
- Gói miễn phí gửi [300 thư mỗi ngày](https://www.brevo.com/features/email-api/). Hết lượt thì không ai đăng ký
  được tới hôm sau.
- Brevo ngừng hoạt động thì đăng ký cũng ngừng; đăng nhập không bị ảnh hưởng.
- Thư chào mừng gửi một lần, không gửi lại khi lỗi.
