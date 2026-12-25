# ADR-0034: Kết bạn là một dòng cho mỗi cặp, không phải điều kiện để nhắn riêng

- Trạng thái: Đề xuất
- Ngày: 2026-12-25

## Bối cảnh

Người dùng thử muốn kết bạn và nhắn riêng. Chat riêng đã có (ADR-0022) nhưng muốn mở thì phải nhớ tên để gõ vào ô
tìm, và app chưa có danh sách người hay liên lạc.

## Quyết định

- Bảng `friendship` có một dòng cho mỗi cặp: `user_id` là người gửi lời mời, `receiver_id` là người nhận,
  `accepted_at` trống là còn chờ. `pair_key` duy nhất, cùng dạng với `user_group.direct_key`, nên hai người mời nhau
  cùng lúc cũng chỉ có một dòng. Người thứ hai mời lại thì coi như đồng ý.
- Từ chối, rút lời mời và hủy kết bạn đều xóa dòng đó. Người kia không nhận thông báo.
- Ai cũng nhắn riêng được như ADR-0022, không cần là bạn bè. Kết bạn chỉ để có danh sách và mở chat nhanh. Hủy kết bạn
  không đụng tới cuộc chat và tin cũ.
- Lời mời đang chờ là một mục trên chuông (ADR-0020). Mỗi người có tối đa 50 lời mời đã gửi mà chưa được trả lời.
- Nằm trong module `groups`, vì danh sách bạn bè là một phần của trang Chat và module không được import lẫn nhau.

## Phương án đã cân nhắc

- Phải là bạn bè mới nhắn riêng được: ít tin lạ hơn, nhưng thêm một bước chờ trong khi người dùng đang khó tìm chỗ nhắn
  riêng. Muốn đổi thì chỉ cần kiểm tra thêm trong `open_direct_chat`.
- Hai dòng cho mỗi cặp, mỗi người một dòng: truy vấn ngắn hơn, nhưng phải giữ hai dòng luôn khớp nhau.
- Giữ lại lời mời bị từ chối để không cho mời lại: chặt hơn, nhưng lỡ bấm từ chối thì không mời lại được.

## Hệ quả

- Người bị từ chối mời lại được. App mở rộng ra ngoài nhóm quen biết thì cần thêm chặn người dùng.
- Lời mời từ hay tới tài khoản đang bị khóa được ẩn đi, và hiện lại khi mở khóa.
