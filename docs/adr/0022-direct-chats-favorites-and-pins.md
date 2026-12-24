# ADR-0022: Chat riêng là nhóm hai người; yêu thích và ghim tin

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

Người dùng muốn phần chat giống Messenger và Teams: nhắn riêng cho từng người, đánh dấu cuộc trò chuyện hay dùng,
và ghim tin quan trọng. Nhóm đã có sẵn gửi tin, ảnh, emoji, cập nhật tin mới và số chưa đọc (ADR-0016, 0017).

## Quyết định

Chat riêng:

- Là một `user_group` có đúng hai thành viên và `direct_key` dạng `<id nhỏ>-<id lớn>`. Chỉ mục duy nhất trên cột này
  bảo đảm mỗi cặp chỉ có một cuộc trò chuyện, kể cả khi hai người cùng bấm một lúc.
- Tên hiển thị là tên người kia. Không thêm, mời ra hay rời được, và không tính vào số nhóm tối đa.
- Mở chat với ai cũng được, không cần người kia đồng ý. Người nhận chỉ thấy cuộc trò chuyện khi đã có tin.

Yêu thích là `group_membership.is_favorite`, nên chỉ ảnh hưởng danh sách của chính người đánh dấu.

Ghim là `group_message.pinned_at`. Thành viên nào cũng ghim và bỏ ghim được, tối đa 20 tin. Danh sách ghim vẫn lọc
theo phần lịch sử được chia sẻ (ADR-0021).

## Phương án đã cân nhắc

- Bảng riêng cho chat hai người: tách bạch hơn, nhưng phải viết lại ảnh, cảm xúc, số chưa đọc và cập nhật tin mới.
- Chỉ trưởng nhóm được ghim: chặt hơn, nhưng Messenger và Teams để mọi người cùng ghim, và ghim nhầm thì bỏ được.

## Hệ quả

- Chưa có chặn người khác nhắn. App mở rộng ra ngoài nhóm quen biết thì phải thêm.
- Chỗ nào chỉ dành cho nhóm thật phải tự loại nhóm có `direct_key`.
- Hạ migration 0024 sẽ xóa các cuộc chat riêng, vì bản cũ sẽ hiện chúng như nhóm thường và cho thêm người vào.
