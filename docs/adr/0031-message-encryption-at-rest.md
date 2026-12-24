# ADR-0031: Mã hóa tin nhắn trước khi lưu, khóa để ngoài database

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

Người dùng thử lo tin nhắn bị lộ. Đường truyền đã có HTTPS, nhưng tin nằm dạng chữ thường trong database: ai có
chuỗi kết nối, lịch sử của Neon hoặc một bản sao lưu là đọc được hết.

## Quyết định

- Mã hóa bằng Fernet (AES-128-CBC kèm HMAC-SHA256) của thư viện `cryptography` đã có sẵn. Khóa là
  `STOA_MESSAGE_ENCRYPTION_KEY`, chỉ nằm ở biến môi trường của Render và ở bản sao mà chủ dự án cất.
- Kiểu cột `EncryptedText`, `EncryptedBytes` (`core/encryption.py`) tự mã hóa khi ghi và giải mã khi đọc, nên không
  chỗ nào trong app quên được. Kiểu của cột trong database không đổi, không cần migration.
- Mỗi giá trị đã mã hóa có dấu `encrypted:v1:` ở đầu. Không có dấu là nội dung cũ, đọc như thường. Nhờ vậy app chạy
  được khi chưa có khóa, và tin cũ, tin mới nằm lẫn nhau được.
- `stoa-keep migrate` chạy mỗi lần container khởi động, sẽ mã hóa nốt tin và ảnh cũ khi đã có khóa. Render Free không
  có shell để chạy lệnh riêng.
- Khóa viết sai dạng thì app không khởi động. Khóa thiếu hoặc không phải khóa đã dùng thì app vẫn chạy, tin hiện
  "[Không giải mã được nội dung này]" và log báo lỗi; đặt lại đúng khóa là đọc được.

| Dữ liệu trong database | Mã hóa |
|---|---|
| Chữ của tin, gồm cả chat riêng, tin được ghim và tin được trích khi trả lời | Có |
| Ảnh và GIF trong tin | Có |
| Chi tiết trong dòng báo, ví dụ tên nhóm mới, nội dung khoản chi | Có |
| Ai gửi, gửi lúc nào, vào nhóm nào, kích thước ảnh, cảm xúc, ai được nhắc tên | Không |
| Tên nhóm, emoji nhóm tự thêm, chi tiêu nhóm | Không |
| Nhật ký, chi tiêu và lịch cá nhân, góp ý | Không |

Đoạn trích và tin ghim được đọc từ tin gốc, không có bản chép riêng. Thông báo đẩy không lưu nội dung và đã được mã
hóa trên đường đi (ADR-0027). Log không có nội dung tin. File xuất dữ liệu là chữ thường vì người dùng tải về để đọc.

## Phương án đã cân nhắc

- Mã hóa đầu cuối: chủ dự án cũng không đọc được, nhưng mất thiết bị là mất tin, và chia sẻ lịch sử cho người mới vào
  nhóm khó hơn nhiều.
- Suy khóa từ `STOA_SECRET_KEY`: không phải thêm biến, nhưng khóa đó Render tự sinh và có thể phải đổi, đổi là mất tin.
- `pgcrypto` trong Postgres: khóa đi kèm câu lệnh nên có thể nằm trong log của database.

## Hệ quả

- Người có cả khóa lẫn database, tức là chủ dự án, vẫn đọc được tin. Không được nói với người dùng là "không ai đọc
  được".
- Mất khóa là mất tin và ảnh cũ. Bản sao lưu chỉ có ích khi còn khóa.
- Không tìm trong tin nhắn bằng SQL được; muốn có thì giải mã rồi tìm trong Python như ADR-0023.
- Chưa có cách đổi khóa. Khi cần thì dùng `MultiFernet` để đọc bằng khóa cũ và ghi bằng khóa mới.
- Quay lại image trước ADR này thì tin đã mã hóa hiện thành chuỗi ký tự, nhưng không mất.
- Bản chữ thường của tin cũ còn trong lịch sử 6 giờ của Neon sau khi mã hóa.
