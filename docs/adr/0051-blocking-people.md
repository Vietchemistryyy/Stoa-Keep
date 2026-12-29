# ADR-0051: Chặn người dùng chỉ có hiệu lực giữa hai người, không đụng tới nhóm chung

- Trạng thái: Đề xuất
- Ngày: 2026-12-29

## Bối cảnh

Ai có tài khoản cũng nhắn riêng và mời kết bạn được với bất kỳ ai (ADR-0022, ADR-0034). Cả hai ADR đều ghi rằng khi app
mở rộng ra ngoài nhóm quen biết thì phải có cách chặn (#288).

## Quyết định

- Bảng `user_block`: `user_id` là người chặn, `blocked_user_id` là người bị chặn. `pair_key` cùng dạng với
  `user_group.direct_key`, nên một truy vấn biết cả hai chiều. Hai người chặn nhau thì có hai dòng, ai bỏ chặn phần nấy.
- Có chặn ở một chiều bất kỳ thì chat riêng của hai người chỉ còn đọc được: không gửi, chuyển tiếp tới, sửa, thả cảm
  xúc hay ghim. Sửa tin cũng bị cấm vì chữ mới sẽ hiện ra ở phía người chặn. Xóa tin của mình thì vẫn được.
- Chặn xóa luôn quan hệ bạn bè và lời mời đang chờ. Hai người không mời kết bạn, không tìm thấy nhau, không thêm nhau
  vào nhóm và không thấy trạng thái hoạt động của nhau.
- Người bị chặn không nhận thông báo. Khi thử nhắn, họ chỉ đọc được "Bạn không nhắn được cho người này".
- Nhóm có cả hai người không đổi gì.

## Phương án đã cân nhắc

- Ẩn tin của người bị chặn trong nhóm chung: kín hơn, nhưng cuộc trò chuyện thành đứt đoạn, và hóa đơn của họ vẫn phải
  hiện để số nợ khớp. Không muốn gặp nữa thì rời nhóm, hoặc trưởng nhóm mời họ ra.
- Cho người bị chặn gửi tin như thường nhưng không giao: họ không đoán được là bị chặn, nhưng app nói dối họ và lưu những
  tin không ai đọc.
- Thêm trạng thái vào `friendship`: bớt một bảng, nhưng bảng đó có một dòng cho mỗi cặp nên không ghi được hai người cùng
  chặn nhau.

## Hệ quả

- Người bị chặn có thể đoán ra, vì ô viết biến mất.
- Người thứ ba vẫn thêm được cả hai vào cùng một nhóm.
- Ảnh đại diện và mốc đã xem trong chat cũ vẫn hiện, vì tin cũ vẫn còn.
- Chỗ nào thêm cách liên hệ mới giữa hai người thì phải tự kiểm tra `blocks.py`.
