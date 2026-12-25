# ADR-0038: Bạn bè và người cùng cuộc trò chuyện thấy ảnh đại diện của nhau, app nhớ cuộc mở gần nhất

- Trạng thái: Đề xuất
- Ngày: 2026-12-25

## Bối cảnh

Người dùng thử không thấy ảnh và tên của mình trong chat, và vào Chat thì gặp ngay form tạo nhóm (#180). ADR-0012
chỉ cho chủ tài khoản xem ảnh của mình, nên trong chat ai cũng là một chữ cái. Bố cục mới theo Messenger: điện thoại
mở ra danh sách, máy tính mở lại cuộc đã xem gần nhất như Teams.

## Quyết định

- Ảnh đại diện tải được bởi bạn bè đã đồng ý, người đang cùng nhóm hoặc chat riêng, và người còn ở nhóm có tin cũ của
  chủ ảnh. Những người khác, kể cả admin, nhận 404 (ADR-0007). Người chỉ mới gửi hay nhận lời mời thì chưa thấy.
- Kiểm tra quyền ở mỗi lần tải (`GET /groups/avatars/{user_id}/{version}`). Địa chỉ chứa mã của ảnh như ADR-0012, nên
  đổi ảnh thì địa chỉ cũ hết tác dụng. Trình duyệt đã tải rồi thì có thể còn giữ bản cũ.
- Kết quả tìm người vẫn chỉ hiện chữ cái đầu, để không ai lướt được ảnh của người lạ.
- Lần gần nhất mở cuộc trò chuyện nằm ở cột `group_membership.last_opened_at`. Máy tính chuyển từ `/groups` tới cuộc
  đó bằng JavaScript khi màn hình đủ rộng, vì máy chủ không biết cỡ màn hình.

## Phương án đã cân nhắc

- Ai trong app cũng xem được ảnh: đơn giản hơn, nhưng đăng ký đang mở cho người lạ.
- Hỏi từng người có muốn cho xem không: thêm một lựa chọn trong khi ai đặt ảnh cũng để người khác nhận ra mình. Trang
  Hồ sơ và trang Quyền riêng tư nói rõ ai thấy ảnh.
- Nhớ cuộc gần nhất trong trình duyệt: không cần cột mới, nhưng đổi máy thì mất và người dùng chung máy thấy của nhau.

## Hệ quả

- Người đã đặt ảnh từ trước cũng được bạn bè và người cùng cuộc trò chuyện thấy ảnh, không phải bấm gì thêm.
- Không có JavaScript thì máy tính cũng dừng ở danh sách.
