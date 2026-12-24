# ADR-0030: Trao vai trò trưởng nhóm bằng một cột, không trao thì theo thứ tự vào

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

ADR-0016 lấy người vào sớm nhất làm trưởng nhóm, nên muốn đổi trưởng nhóm thì người đó phải rời nhóm. Tên nhóm cũng
không sửa được sau khi tạo.

## Quyết định

- `group_membership.is_lead` đánh dấu người được trao vai trò. Không ai có dấu này thì trưởng nhóm vẫn là người vào
  sớm nhất, nên nhóm cũ không cần chuyển dữ liệu và nhóm luôn có trưởng nhóm khi người được trao rời đi.
- Chỉ trưởng nhóm trao được, có hiệu lực ngay và không cần người kia đồng ý, như Messenger.
- Thành viên nào cũng đổi được tên nhóm. Dòng báo ghi rõ ai đổi, và lượt đổi tính chung vào mức 20 lần mỗi phút.

## Phương án khác

- Lưu trưởng nhóm ở `user_group.lead_id`: xóa tài khoản trưởng nhóm thì phải tự chọn người thay.
- Chỉ trưởng nhóm đổi được tên: chặt hơn, nhưng đổi nhầm thì sửa lại được ngay.

## Hệ quả

- Mọi chỗ hỏi ai là trưởng nhóm phải đi qua `list_members`, không tự xếp theo `id`.
