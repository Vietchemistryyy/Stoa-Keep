# ADR-0017: Lưu ảnh và GIF của nhóm trong database, có mức trần

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

Nhóm thử nghiệm khoảng 10 người muốn gửi ảnh và GIF. ADR-0012 đã ghi: khi app lưu nhiều ảnh thì nên chuyển
sang kho file. Kho file cần chủ dự án mở thêm một dịch vụ và giữ thêm một bộ khóa, trong khi tính năng còn
đang thử. Neon Free có 1 GB cho cả app, Render Free có 0,1 CPU và 512 MB bộ nhớ.

## Quyết định

- Ảnh nằm trong bảng `group_image`, một ảnh cho mỗi tin. Mức trần: 30 MB mỗi người, 300 MB cả app, để ảnh
  không bao giờ lấn hết chỗ của chi tiêu và nhật ký. Chạm mức thì từ chối ảnh mới, không tự xóa ảnh cũ.
- File gửi lên tối đa 500 KB. Ảnh chụp điện thoại thường nặng vài MB nên trình duyệt thu nhỏ trước khi gửi;
  không có JavaScript thì phải tự chọn ảnh nhẹ hơn.
- Ảnh tĩnh vẽ lại thành WebP, cạnh dài tối đa 1280 điểm, không giữ dữ liệu kèm theo như vị trí chụp. Máy
  chủ luôn làm lại từ đầu, không tin phần trình duyệt đã làm.
- GIF giữ nguyên file gốc sau khi kiểm tra: tối đa 500 KB, 800 x 800 điểm, 300 khung hình. Vẽ lại từng khung
  hình quá chậm với 0,1 CPU. Ảnh luôn được trả với đúng `Content-Type` và `nosniff` nên trình duyệt không
  chạy nó như trang web.
- Ảnh đại diện và ảnh nhóm dùng chung `core/pictures.py`, nên cả app mỗi lúc chỉ giải mã một ảnh.
- Mọi lần tải ảnh đều kiểm tra người tải đang ở trong nhóm. Xóa tin thì xóa hẳn ảnh.

## Phương án đã cân nhắc

- Cloudflare R2 hoặc S3: đúng hướng khi có nhiều ảnh. Chuyển sang khi kho ảnh tới khoảng 200 MB hoặc khi
  tính năng nhóm được giữ lại chính thức.
- Ổ đĩa của máy chủ: Render Free xóa file sau mỗi lần khởi động lại.
- Kho GIF có sẵn để tìm: gửi từ khóa người dùng gõ ra dịch vụ ngoài.

## Hệ quả

- Backup database lớn thêm tối đa khoảng 300 MB.
- Người đã rời nhóm có thể vẫn còn ảnh đã xem trong bộ nhớ của trình duyệt họ.
- GIF còn giữ phần chú thích có trong file gốc.
