# ADR-0045: Tắt thông báo có giờ hết, so giờ lúc gửi

- Trạng thái: Đề xuất
- Ngày: 2026-12-25

## Bối cảnh

Trước đây tắt thông báo một cuộc trò chuyện là tắt hẳn tới khi tự bật lại, còn tạm im trên mọi máy (ADR-0027) chỉ có một
giờ hoặc tới 8 giờ sáng. Người dùng muốn chọn được cả hai kiểu: tắt một lúc, hoặc tắt tới khi mở lại.

## Quyết định

- Hai nơi dùng chung các mốc 15 phút, 1 giờ, 8 giờ, 24 giờ và tới khi bật lại, tính bằng `quiet_end` trong `core/push.py`.
  Tạm im trên mọi máy giữ thêm mốc tới 8 giờ sáng.
- Mỗi nơi có hai cột: một cột giờ hết (`group_membership.muted_until`, `user.push_paused_until`) và một cột cho kiểu không
  có giờ hết (`group_membership.is_muted`, `user.is_push_paused_indefinitely`). Chọn lại thì ghi đè cả hai.
- Không có việc nào chạy lúc hết giờ. Lúc gửi thông báo và lúc vẽ nút, máy chủ so giờ hết với bây giờ.

## Phương án khác

- Chạy một việc đúng giờ để xóa trạng thái: Render Free ngủ khi không ai dùng nên không đúng giờ được (ADR-0027).
- Một cột, dùng một ngày rất xa cho "tới khi bật lại": ít cột hơn, nhưng mọi chỗ hiện giờ phải biết ngày đặc biệt đó.

## Hệ quả

- Cuộc trò chuyện đã tắt từ trước giữ nguyên: tắt tới khi bật lại.
- Trang đang mở lúc hết giờ vẫn vẽ nút "đang tắt" tới lần tải sau, dù thông báo đã có lại.
