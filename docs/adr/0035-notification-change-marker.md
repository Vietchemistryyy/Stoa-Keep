# ADR-0035: Trang hỏi mã thay đổi trước, có thay đổi mới đọc database

- Trạng thái: Đề xuất
- Ngày: 2026-12-25

## Bối cảnh

Người dùng không thấy số tin mới trên tiêu đề thẻ. Theo ADR-0020 và ADR-0027, trang ngừng hỏi sau 10 phút không ai
đụng tới, và ngừng ngay khi thẻ bị ẩn nếu đã bật thông báo ngoài trang. Đó lại là lúc cần con số nhất. Lý do ngừng là
để Neon Free được ngủ: mỗi lần hỏi đều phải đọc database để biết ai đang đăng nhập.

## Quyết định

- Máy chủ giữ trong bộ nhớ một mã ngẫu nhiên, đổi sau mỗi lần ghi database (`core/notifications.py`).
- Trang hỏi mã này ở `/notifications/change-marker`, mỗi 5 giây khi đang được dùng và 20 giây khi không. Mã khác lần trước mới hỏi chuông. Khi mã đổi thì
  database vừa được ghi nên đang thức sẵn, đọc thêm không làm nó thức lâu hơn đáng kể.
- Thẻ bị ẩn, để yên, hay đã bật thông báo ngoài trang đều hỏi như nhau. Dừng sau 12 giờ không ai đụng tới.
- Đường dẫn này không kiểm tra đăng nhập, vì việc đó phải đọc database. Người lạ chỉ biết được là vừa có ai đó ghi gì,
  không biết ai, việc gì hay bao nhiêu lần.

Phần nhịp hỏi trong ADR-0020 được thay bằng quyết định này. Nhịp hỏi tin trong cuộc trò chuyện đang mở (ADR-0016)
giữ nguyên.

## Phương án đã cân nhắc

- Hỏi chuông mãi như cũ: chỉ sửa một con số, nhưng một thẻ bỏ quên cũng giữ database thức và hết giờ của tháng.
- Chỉ dựa vào Web Push: người chưa bật, đang tạm im, đã tắt cuộc trò chuyện hay bị hệ điều hành chặn thì không có số.
- Server-Sent Events: tới ngay, nhưng phải giữ kết nối cho từng thẻ và tự nối lại.

## Hệ quả

- Một thẻ còn mở giữ Render thức tới 12 giờ sau lần dùng cuối. Một service chạy suốt tháng hết 744 trong 750 giờ
  miễn phí, nên vẫn đủ. Thêm service thứ hai vào cùng workspace thì phải tính lại.
- Mã nằm trong bộ nhớ nên chỉ đúng khi app chạy một process. Chạy nhiều process thì phải đưa mã ra nơi dùng chung.
- Trình duyệt giảm nhịp của thẻ ẩn, nên số có thể chậm tới khoảng một phút. Thẻ bị trình duyệt cho ngủ hẳn để tiết
  kiệm bộ nhớ thì không cập nhật được; lúc đó chỉ có Web Push báo được.
