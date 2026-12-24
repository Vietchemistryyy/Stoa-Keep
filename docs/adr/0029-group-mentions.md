# ADR-0029: Nhắc tên bằng chữ thường, máy chủ tìm người lúc gửi

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

Người dùng muốn gõ @ để gọi tên một người trong nhóm, và người đó phải biết mình được gọi.

## Quyết định

- Tin lưu đúng chữ người gửi gõ: "@Lan Anh xem nhé". Lúc gửi, máy chủ so các tên sau dấu @ với tên thành viên đang ở
  trong nhóm, không phân biệt hoa thường, tên dài trước (`groups/mentions.py`). "@mọi người" gọi cả nhóm.
- Ai được nhắc lưu ở `group_message_mention` kèm tên lúc nhắc. Đổi tên hay rời nhóm thì tin cũ vẫn tô đúng chữ.
- Người được nhắc nhận thông báo ngoài trang riêng, kể cả khi đã tắt cuộc trò chuyện. Tạm im thì vẫn không nhận.
- Gợi ý khi gõ @ chỉ là trợ giúp ở trình duyệt: nó chèn chữ, không gửi thêm dữ liệu nào.

## Phương án đã cân nhắc

- Lưu mã người trong tin, ví dụ `@{17}`: phân biệt được hai người trùng tên, nhưng mọi chỗ đọc tin (danh sách, ghim,
  thông báo, file xuất) đều phải đổi mã thành tên, và không có JavaScript thì không nhắc được.

## Hệ quả

- Hai người trùng tên trong một nhóm thì cả hai cùng được nhắc.
- Chat riêng không có nhắc tên, vì tin nào cũng là gửi cho người kia.
