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

- Mỗi người tìm hụt tối đa 30 lần trong 24 giờ, đếm trong bảng `people_search_miss`. Quá mức thì chỉ còn tìm được theo
  tên cho tới khi các lần hụt cũ qua 24 giờ. Gõ tiếp một chữ đã hụt không tính thêm, nên gõ cả một email chưa có tài
  khoản chỉ tốn một lần. Bảng chỉ lưu HMAC của chữ đã gõ.
- Dò từng chữ một email cần khoảng 200 lần thử, nên giờ mất nhiều ngày thay vì vài phút. Vẫn dò được nếu đủ kiên trì;
  muốn chặn hẳn thì phải cho người dùng tự ẩn khỏi tìm kiếm.
- Chữ gõ vào ô tìm nằm trong địa chỉ trang, nên log của app bỏ phần sau dấu hỏi.
