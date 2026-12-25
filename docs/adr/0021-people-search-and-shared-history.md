# ADR-0021: Tìm người trong app và lịch sử chat được chia sẻ

- Trạng thái: Đề xuất; phần tìm theo tên và không tìm theo email được thay bằng [ADR-0046](0046-people-search-by-email.md)
- Ngày: 2026-12-24

## Bối cảnh

Thêm người vào nhóm phải gõ đúng cả email, và người mới luôn đọc được mọi tin cũ. Người dùng muốn có gợi ý khi
gõ tên, và muốn chọn chia sẻ bao nhiêu lịch sử, như Microsoft Teams. Tới nay một tài khoản không biết app còn
những ai khác.

## Quyết định

Tìm người (`core/people.py`):

- Người đã đăng nhập tìm được mọi tài khoản không bị khóa, theo tên hiển thị, từ 2 ký tự, tối đa 8 kết quả.
- Kết quả chỉ có tên và email che bớt (`mi***@gmail.com`). Không tìm theo email, để không dò được email của ai.
  Gõ đúng cả email vẫn thêm được, và vẫn bị giới hạn số lần sai.
- Ảnh đại diện vẫn chỉ chủ tài khoản xem được (ADR-0012).

Lịch sử được chia sẻ:

- `group_membership.hidden_up_to_revision` là số thứ tự của tin cuối cùng không được chia sẻ; 0 là đọc được
  hết. Chọn "7 ngày gần đây" thì mốc được tính một lần lúc thêm, không trôi theo thời gian.
- Mọi truy vấn đọc tin đi qua `_is_shared_with` trong `groups/service.py`, gồm cả ảnh, cảm xúc và số chưa đọc.
- Mặc định là không chia sẻ. Người đã ở trong nhóm từ trước giữ quyền đọc hết.

## Phương án đã cân nhắc

- Lưu mốc theo ngày giờ: dễ đọc hơn, nhưng mọi thứ khác trong chat đã so theo số thứ tự, và hai tin cùng thời
  điểm thì không phân biệt được.
- Chỉ gợi ý người đã từng ở chung nhóm: kín hơn, nhưng người mới dùng app thì không tìm được ai.

## Hệ quả

- Ai có tài khoản cũng biết tên hiển thị của người khác trong app. App mở rộng ra ngoài nhóm quen biết thì phải
  xem lại điểm này.
- Rời nhóm rồi được thêm lại thì áp dụng mốc mới, kể cả với tin của chính người đó.
- Khoản chi chung của nhóm không theo mốc này: thành viên nào cũng thấy đủ để số nợ khớp nhau.
