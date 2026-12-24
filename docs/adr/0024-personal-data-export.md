# ADR-0024: Xuất dữ liệu cá nhân, phần nào trong nhóm thuộc về người xuất

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

CORE-04 yêu cầu người dùng xuất được toàn bộ dữ liệu của mình ra JSON và CSV. Khi viết yêu cầu này mỗi dòng dữ liệu
chỉ có một chủ. Nay có nhóm, chat riêng và chi tiêu nhóm, nơi nhiều người cùng đọc một dữ liệu (ADR-0016). File đã
tải về thì không thu hồi được, kể cả khi người kia xóa tin. App chạy trên Render Free với 512 MB bộ nhớ và 0,1 CPU.

## Quyết định

Trong nhóm và chat riêng, dữ liệu của một người là những gì chính họ viết, gửi, trả hoặc có phần:

- Có: tin và ảnh mình đã gửi, emoji mình thêm, khoản chi mình trả hoặc có phần, tên các nhóm đang tham gia. Với chat
  riêng, tên cuộc trò chuyện là tên hiển thị của người kia, như đang thấy trên màn hình.
- Không có: tin, ảnh, cảm xúc và email của người khác, danh sách thành viên, tên người trả và người cùng chia tiền.
  Chat riêng chưa có tin nào cũng không có, vì người nhận chưa được biết nó tồn tại (ADR-0022).
- Rời nhóm rồi thì tin và khoản chi của mình vẫn có, còn tên nhóm để trống vì có thể đã đổi sau đó. Đây là chỗ duy
  nhất đọc dữ liệu nhóm mà không cần đang là thành viên, và chỉ đọc dòng của chính mình.

Ngoài nhóm thì xuất hết, trừ mật khẩu, phiên đăng nhập, bộ đếm đăng nhập sai và nhật ký quản trị. Cảm xúc mình đã thả
cũng không xuất, vì không có nghĩa khi thiếu tin của người khác.

Cách tạo file:

- Một file zip gồm `du-lieu.json`, một file CSV cho mỗi bảng và thư mục ảnh.
- Module tự khai báo bảng của mình và `main.py` đăng ký, giống trang tổng kết (ADR-0009).
- Đọc database từng đợt, từng ảnh một, ghi ra file tạm trên ổ đĩa. Xong mới gửi, và lúc gửi không giữ kết nối
  database nào.
- Ô CSV bắt đầu bằng `=`, `+`, `-`, `@` có thêm dấu nháy đơn, vì tên nhóm và khoản chi chung có thể do người khác
  viết và Excel sẽ chạy nó như công thức. Bản JSON giữ nguyên chữ gốc.

## Phương án đã cân nhắc

- Xuất cả cuộc trò chuyện như đang thấy: dễ đọc lại hơn, nhưng đưa lời của người khác ra khỏi app mà họ không biết.
- Vừa tạo vừa gửi, không cần file tạm: nhưng lỗi giữa chừng thì người dùng nhận file hỏng, và mạng chậm thì kết nối
  database bị giữ theo.
- Tạo file ở nền rồi gửi đường dẫn qua thư: hợp với dữ liệu lớn, nhưng cần hàng đợi và nơi lưu file.

## Hệ quả

- Tin trong file là lời một phía, thiếu ngữ cảnh.
- Cần chỗ trống trên ổ đĩa tạm bằng cỡ file; mỗi người lưu tối đa 30 MB ảnh (ADR-0017).
- Chưa nhập ngược file này vào app được.
