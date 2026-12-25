# ADR-0046: Tìm người bằng phần đầu của email là chính

- Trạng thái: Đề xuất
- Ngày: 2026-12-25

## Bối cảnh

ADR-0021 chỉ cho tìm theo tên hiển thị, để không ai dò được email. Nhưng tên trùng nhau được và đổi được, nên
người dùng không chắc mình đang kết bạn với đúng người. Người dùng muốn tìm bằng email là chính, và gõ vài chữ
đầu là có gợi ý (#222).

## Quyết định

- `find_people` trả người có email bắt đầu bằng chữ đang gõ, từ 3 ký tự, đứng trước người có tên khớp. Vẫn tối
  đa 8 kết quả, và áp dụng cho mọi ô tìm người.
- Dán đúng cả email thì ra đúng người đó, kèm email đầy đủ.
- Kết quả chỉ hiện lại phần email người tìm đã tự gõ đúng (`minh.t***@gmail.com`). Tìm theo tên thì vẫn che như cũ
  (`mi***@gmail.com`).
- Trang Quyền riêng tư nói rõ người khác tìm được mình bằng email.

## Phương án đã cân nhắc

- Phải gõ đúng cả email: không dò được, nhưng không có gợi ý khi đang gõ như người dùng muốn.
- Hiện đủ email trong kết quả: dễ nhận ra nhất, nhưng gõ ba chữ là lấy được email của người lạ.

## Hệ quả

- Người đã đăng nhập, nếu kiên trì gõ thử từng chữ, vẫn dò ra được cả email của người khác. Chấp nhận được khi app
  còn là nhóm quen biết; mở rộng ra ngoài thì cần giới hạn số lần tìm hoặc cho người dùng tự ẩn khỏi tìm kiếm.
