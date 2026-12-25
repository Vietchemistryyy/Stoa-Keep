# ADR-0037: Thẻ xem trước của link do máy chủ tải, chặn địa chỉ nội bộ

- Trạng thái: Đề xuất
- Ngày: 2026-12-25

## Bối cảnh

Người dùng dán link TikTok, YouTube vào chat và muốn thấy đó là gì trước khi bấm. Muốn có tiêu đề và ảnh thì phải có
ai đó mở trang được gửi. Trình duyệt không đọc được nội dung trang khác, nên việc này là của máy chủ.

## Quyết định

- Link là chữ thường trong tin, được nhận ra mỗi lần đọc (`groups/links.py`), nên tin cũ cũng bấm được.
- Gửi tin xong, một luồng riêng tải trang của link đầu tiên rồi lưu thẻ vào `group_link_preview` và tăng
  `changed_revision` của tin, như khi thả cảm xúc. Các trang đang mở nhận thẻ ở lần hỏi kế tiếp.
- YouTube dùng oEmbed; trang khác đọc thẻ Open Graph. TikTok thì đọc từ JSON nằm trong trang bài đăng: ngày 25/12/2026,
  oEmbed của họ không còn trả tiêu đề và ảnh, trang cũng không có Open Graph. Link rút gọn được mở ra trước. Không lấy
  được thì tin chỉ có link.
- Ảnh được vẽ lại thành WebP cạnh dài tối đa 640 điểm và trả từ app. Người xem không gửi gì tới trang ngoài cho tới
  khi bấm, và Content-Security-Policy giữ nguyên. Ảnh tính vào mức trần của ADR-0017.
- Bấm vào thẻ là mở trang gốc, không phát video trong chat: nhúng trình phát thì phải cho trang ngoài chạy trong app.
- Link, chữ và ảnh của thẻ được mã hóa như tin nhắn (ADR-0031). Log không có địa chỉ nào.

Địa chỉ do người dùng đưa, nên `core/public_web.py` giới hạn:

| Rủi ro | Cách chặn |
|---|---|
| Đọc dịch vụ nội bộ qua máy chủ (SSRF) | Chỉ nối tới IPv4 công khai, cổng mặc định của HTTP và HTTPS |
| Tên miền đổi IP sau lúc kiểm tra | Nối thẳng tới IP đã kiểm tra, chứng chỉ vẫn phải đúng tên miền |
| Trang công khai chuyển hướng vào trong | Kiểm tra lại ở mỗi lần chuyển, tối đa 5 lần |
| Trang rất nặng, nén nhiều lớp hoặc trả lời nhỏ giọt | Cắt ở 1 MB (ảnh 3 MB), không nhận nội dung nén, dừng sau khoảng 10 giây |
| Nhiều link cùng lúc làm nghẽn app | Tối đa hai trang cùng lúc, ở luồng riêng |

## Phương án đã cân nhắc

- Dịch vụ tạo thẻ có sẵn (Iframely, Microlink): đọc được nhiều trang hơn, nhưng mọi link trong chat bị gửi cho bên
  thứ ba.
- Không lưu, tải lại mỗi lần xem: chậm, và trang ngoài đếm được số lần xem.
- Trình duyệt người gửi tự tạo thẻ: bị trình duyệt chặn, và người gửi giả được nội dung thẻ.

## Hệ quả

- Facebook và Instagram thường bắt đăng nhập nên hay không có thẻ.
- TikTok không cam kết giữ cách làm trang như hiện nay. Họ đổi thì link TikTok mất thẻ cho tới khi app sửa theo.
- Thẻ giữ nội dung lúc gửi; bài gốc bị sửa hay xóa thì thẻ không đổi.
- Máy chủ khởi động lại đúng lúc đang tải thì tin đó không có thẻ.
