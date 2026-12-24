# ADR-0010: Quyền của admin với tài khoản người khác

- Trạng thái: Đề xuất
- Ngày: 2026-12-22

## Bối cảnh

App cần một admin giúp được người quên mật khẩu, chặn được tài khoản xấu và đóng mở đăng ký. App chưa
gửi email, nên chưa thể để người dùng tự đặt lại mật khẩu. Quyền này không được trở thành đường đọc chi
tiêu và nhật ký của người khác (ADR-0007).

## Quyết định

- Quyền admin là cột `user.is_admin`, chỉ đổi bằng lệnh `stoa-keep grant-admin` trên máy chủ.
- Admin đặt lại mật khẩu bằng một mật khẩu tạm do app sinh ngẫu nhiên, chỉ hiện một lần. Người dùng phải
  đổi mật khẩu đó trước khi vào được trang khác.
- Đặt lại mật khẩu, khóa và xóa đều đăng xuất ngay mọi thiết bị của tài khoản đó.
- Mỗi thao tác lên tài khoản đòi nhập lại mật khẩu của admin, để người mượn được máy đang mở không làm
  gì được.
- Admin không thao tác lên chính mình, và quyền được kiểm tra lại sau khi khóa dòng trong database. Nhờ
  vậy luôn còn ít nhất một admin dùng được, kể cả khi hai admin khóa nhau cùng lúc.
- Mọi thao tác ghi vào `admin_action` trong cùng transaction: ai, làm gì, với tài khoản nào, lúc nào.
- Admin bật tắt đăng ký trên web; lựa chọn này thay cho `STOA_SIGNUP_ENABLED`.

## Phương án đã cân nhắc

- Admin tự gõ mật khẩu mới cho người dùng: dễ thành mật khẩu yếu và dùng lại.
- Gửi liên kết đặt lại qua email: tốt nhất, làm khi app gửi được email.
- Đánh dấu đã xóa thay vì xóa hẳn: giữ lại dữ liệu cá nhân mà người dùng tưởng đã xóa.

## Hệ quả

- Không có trang nào cho admin xem dữ liệu riêng, nhưng admin biết mật khẩu tạm nên về kỹ thuật vẫn có
  thể đăng nhập thay người dùng. Việc này để lại dấu vết: thao tác nằm trong nhật ký, và mật khẩu cũ của
  người dùng không còn dùng được. Người có quyền vào database cũng đọc được dữ liệu như trước.
- Ngoại lệ duy nhất là góp ý ở `/feedback`: người dùng chủ động gửi cho admin, và trang gửi nói rõ admin thấy
  nội dung, tên và email người gửi (CORE-14).
- Nhật ký giữ lại email của tài khoản đã xóa.
- Admin duy nhất mà quên mật khẩu thì không tự đặt lại được trên web; phải tạo tài khoản mới rồi nâng
  quyền bằng lệnh trên máy chủ.
