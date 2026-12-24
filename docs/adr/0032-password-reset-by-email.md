# ADR-0032: Đặt lại mật khẩu bằng mã qua email, chỉ khi email đã xác minh

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

Quên mật khẩu thì phải nhờ admin (ADR-0010), còn admin duy nhất mà quên thì không vào được nữa. App nay gửi
được thư (ADR-0019). Nhưng tài khoản có từ trước chưa xác minh email: địa chỉ có thể không có thật, hoặc là của
người khác do gõ nhầm.

## Quyết định

- Trang `/forgot-password` gửi mã 8 ký tự, người dùng nhập mã cùng mật khẩu mới. Xong thì mọi thiết bị khác bị
  đăng xuất.
- Chỉ gửi cho tài khoản có `email_verified_at` và không bị khóa. Nếu gửi cả cho email chưa xác minh thì người
  giữ hộp thư đó đọc được chi tiêu và nhật ký của chủ tài khoản.
- Tài khoản có từ trước tự xác minh email tại `/profile`, khi đang đăng nhập, cũng bằng mã.
- Tài khoản tạo bằng Google (ADR-0033) chưa có mật khẩu cũng dùng cách này để đặt mật khẩu đầu tiên.
- Mọi email đều nhận cùng câu trả lời, và thư gửi sau khi trang đã trả lời, để không lộ ai có tài khoản.
- Mã là HMAC của mục đích, tài khoản, mật khẩu hiện tại và quãng 15 phút, ký bằng `STOA_SECRET_KEY`. Mã không
  phải lưu, và đổi mật khẩu xong thì mã đặt lại cũ hết tác dụng. App nhận mã của quãng hiện tại và quãng ngay trước.
- Mỗi email được xin 5 mã mỗi giờ, mỗi IP 10 lần xin và 10 lần nhập sai trong 15 phút, đếm trong bộ nhớ.

## Phương án đã cân nhắc

- Đường dẫn đặt lại trong thư: Brevo đổi đường dẫn thành địa chỉ theo dõi của họ và
  [người dùng chưa thấy cách tắt](https://community.brevo.com/t/no-way-to-disable-by-option-tracking-in-transactional-e-mail/201/51),
  nên trông giống thư lừa đảo. Mã trong đường dẫn cũng lọt vào log truy cập.
- Mã 6 số như lúc đăng ký: chỉ có một triệu khả năng, nên phải khóa theo email khi nhập sai, và người lạ dùng
  chính cái khóa đó để chặn chủ tài khoản. Mã 8 ký tự có khoảng 850 tỷ khả năng nên không cần khóa theo email.
- Cho tài khoản chưa xác minh đặt lại rồi coi như đã xác minh: tiện hơn, nhưng gõ nhầm email lúc đăng ký là mất
  dữ liệu riêng vào tay người khác.

## Hệ quả

- Tài khoản có từ trước mà chưa xác minh email thì vẫn phải nhờ admin. Admin nên xác minh email của mình sớm.
- Người vào được hộp thư thì vào được tài khoản.
- Thư không gửi được thì trang không báo, chỉ ghi log.
- Đổi `STOA_SECRET_KEY` thì mã đang chờ hết tác dụng.
