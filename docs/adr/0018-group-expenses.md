# ADR-0018: Chi tiêu nhóm chia đều, số nợ tính từ phần chia

- Trạng thái: Đề xuất, một phần thay thế bởi [ADR-0047](0047-group-bills-in-chat.md)
- Ngày: 2026-12-24

## Bối cảnh

Nhóm thử nghiệm muốn ghi khoản chi chung và biết ai cần trả ai. App đã có module chi tiêu cá nhân, nhưng ở đó
mỗi khoản chỉ có một chủ và một danh mục riêng, còn khoản chung có người trả, người tham gia và nhiều người
cùng xem.

## Quyết định

- Chi tiêu nhóm nằm trong module `groups`, bảng riêng `group_expense` và `group_expense_share`. Không ghi sang
  chi tiêu cá nhân.
- Mỗi khoản chia đều cho những người được chọn. Chia bằng số nguyên, vài người đầu gánh thêm một đồng khi có số
  lẻ, nên tổng các phần luôn bằng số tiền (ADR-0005).
- Số nợ luôn cộng lại từ phần chia, không lưu sẵn. Cả hai chiều cùng cộng từ một bảng nên tổng luôn bằng 0, kể
  cả khi một tài khoản bị xóa.
- Lần trả nợ là một khoản có `is_settlement`, người nhận là người duy nhất trong phần chia. App chỉ nhận đúng
  dòng đang gợi ý, tính lại trong lúc khóa nhóm, nên hai người cùng bấm cũng chỉ ghi một lần.
- Gợi ý ai trả ai: người nợ nhiều nhất trả người được nhận nhiều nhất trước. Nhiều nhất là số người trừ một lần
  chuyển.
- Chỉ dùng VND trong giai đoạn thử. Cột `currency` đã có sẵn để mở rộng.

## Phương án đã cân nhắc

- Nhập số tiền riêng cho từng người: linh hoạt hơn nhưng form dài. `group_expense_share` đã lưu số tiền từng
  người, nên thêm sau không phải đổi bảng.
- Lưu số dư của từng người: đọc nhanh hơn nhưng có thể lệch khi xóa khoản cũ. Nhóm nhỏ nên cộng lại là đủ.
- Tìm số lần chuyển ít nhất tuyệt đối: bài toán khó, lợi rất ít với nhóm nhỏ.

## Hệ quả

- Ghi sai thì xóa rồi ghi lại, chưa sửa được tại chỗ.
- Người rời nhóm khi còn nợ vẫn hiện trong phần số dư cho tới khi hết nợ.
- Xóa tài khoản thì các khoản người đó trả mất theo, số nợ của nhóm thay đổi.
- App chỉ ghi sổ, không chuyển tiền.
