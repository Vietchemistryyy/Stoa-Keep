# ADR-0029: Nhắc tên bằng chữ thường, máy chủ tìm người lúc gửi

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

Người dùng muốn gõ @ để gọi tên một người trong nhóm, và người đó phải biết mình được gọi.

## Quyết định

- Tin lưu đúng chữ người gửi gõ: "@Lan Anh xem nhé". Trang chat hiện tên không kèm dấu @, và chỉ người được nhắc
  thấy tên nổi bật (#180). Lúc gửi, máy chủ so các tên sau dấu @ với tên thành viên đang ở
  trong nhóm, không phân biệt hoa thường, tên dài trước (`groups/mentions.py`). "@mọi người" gọi cả nhóm.
- Ai được nhắc lưu ở `group_message_mention` kèm tên lúc nhắc. Đổi tên hay rời nhóm thì tin cũ vẫn tô đúng chữ.
- Ai trong nhóm cũng bấm được vào tên được nhắc để mở thẻ cá nhân, kể cả khi người đó đã rời nhóm. "@mọi người" và
  tên trùng của hai người thì không bấm được, vì không chỉ đúng một người.
- Trả lời một tin cũng là nhắc người viết tin đó, nên họ được báo dù không ai gõ tên. Tin gốc được chỉ tới bằng
  `group_message.about_message_id`; đoạn trích đọc lại từ tin gốc mỗi lần, nên xóa tin gốc thì đoạn trích mất theo.
- Người được nhắc nhận thông báo ngoài trang riêng, kể cả khi đã tắt cuộc trò chuyện. Tạm im thì vẫn không nhận.
- Gợi ý khi gõ @ chỉ là trợ giúp ở trình duyệt: nó chèn chữ, không gửi thêm dữ liệu nào.

## Phương án đã cân nhắc

- Lưu mã người trong tin, ví dụ `@{17}`: phân biệt được hai người trùng tên, nhưng mọi chỗ đọc tin (danh sách, ghim,
  thông báo, file xuất) đều phải đổi mã thành tên, và không có JavaScript thì không nhắc được.

## Hệ quả

- Hai người trùng tên trong một nhóm thì cả hai cùng được nhắc.
- Chat riêng không có nhắc tên, vì tin nào cũng là gửi cho người kia.
