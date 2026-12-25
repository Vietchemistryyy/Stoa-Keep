# ADR-0041: Sửa tin thì bỏ nội dung cũ, chuyển tiếp là một bản chép không nêu người viết gốc

- Trạng thái: Đề xuất
- Ngày: 2026-12-25

## Bối cảnh

Người dùng muốn sửa tin đã gửi và chuyển tiếp tin sang nơi khác (#206). Khi sửa thì mọi người phải biết tin đã được sửa,
nhưng không được xem lại nội dung cũ. Tin được mã hóa trước khi lưu (ADR-0031).

## Quyết định

- Sửa là ghi đè `group_message.body` và đặt `edited_at`. Chữ mới đi qua cùng kiểu cột `EncryptedText` nên cũng được mã
  hóa. Không có bảng lịch sử sửa.
- Sửa làm tăng `last_revision` của nhóm như thả cảm xúc, nên trang đang mở nhận chữ mới ở lần hỏi kế tiếp, kể cả đoạn
  trích và tin ghim. Không tính là tin chưa đọc và không gửi thông báo.
- Người được nhắc tên được tìm lại theo chữ mới. Link đầu tiên đổi thì bỏ thẻ xem trước cũ và lấy thẻ mới.
- Chuyển tiếp tạo một tin mới của người chuyển, chép chữ, ảnh và thẻ xem trước, có nhãn "Đã chuyển tiếp". Không nói ai
  viết tin gốc, vì người đó có thể không muốn người ngoài nhóm biết. "@tên" trong tin đó không nhắc ai.
- Tin chuyển tiếp không sửa được, để không ai sửa lời rồi vẫn mang nhãn chuyển tiếp.
- Tối đa 20 tin được sửa mỗi phút. Chuyển tiếp tính chung với giới hạn gửi tin, ảnh chép tính vào mức trần của người
  chuyển (ADR-0017).

## Phương án đã cân nhắc

- Lưu các bản cũ và cho xem: minh bạch hơn, nhưng người dùng nói rõ là không muốn.
- Chỉ cho sửa trong một khoảng thời gian: tránh sửa lại chuyện cũ, nhưng nhãn đã đủ để biết và chưa ai cần.
- Chuyển tiếp bằng cách trỏ tới tin gốc: không tốn chỗ cho ảnh, nhưng người nhận không có quyền đọc nhóm gốc.

## Hệ quả

- Không khôi phục được nội dung cũ, kể cả khi có tranh cãi.
- Thông báo ngoài trang đã gửi vẫn giữ chữ cũ.
- Xóa hay sửa tin gốc không ảnh hưởng tới các bản đã chuyển tiếp.
- Sửa và chuyển tiếp cần JavaScript.
