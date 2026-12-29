# ADR-0053: Người nhận xác nhận số thực nhận thay vì nối với ngân hàng

- Trạng thái: Đề xuất
- Ngày: 2026-12-29

## Bối cảnh

Người nợ bấm "Mình đã chuyển" là món nợ hết, dù họ chuyển thiếu. Người dùng muốn biết tiền đã chuyển có khớp nợ không
(#293). Tiền đi thẳng giữa tài khoản cá nhân của hai người, nên app chỉ thấy tiền về nếu người nhận nối ngân hàng với một
dịch vụ báo giao dịch.

## Quyết định

- Lần trả do người nợ ghi thì trừ nợ ngay như cũ, nhưng ở trạng thái chờ: `group_expense.received_confirmed_at` trống.
  Người nhận tự ghi "Mình đã nhận" thì xác nhận luôn.
- Người nhận bấm "Đã nhận đủ", hoặc gõ số thực nhận. Khác số đã báo thì lần trả đổi theo số thực nhận, người trả được
  thông báo và chat có một dòng báo. Nhận đủ thì không báo gì thêm.
- Thiếu thì các hóa đơn của lần trả đó mở lại, số đã nhận được trừ ở dòng "phần đã trả". Dư thì phần dư trừ vào lần
  sau. Cả hai đều theo cách cộng nợ từ phần chia có sẵn (ADR-0047), không lưu thêm số dư nào.
- Mỗi lần trả chỉ xác nhận một lần. Xác nhận nhầm thì hoàn tác lần trả rồi ghi lại.
- Lần trả có trước bản này được migration đánh dấu đã xác nhận.

## Phương án đã cân nhắc

Theo tài liệu của các dịch vụ, xem ngày 29/12/2026:

- SePay: có webhook báo tiền về cho 12 ngân hàng, miễn phí 50 giao dịch mỗi tháng. Mỗi người nhận phải mở tài khoản SePay
  và nối ngân hàng, và SePay thấy giao dịch của tài khoản đó. Có thể thêm sau như một lựa chọn: webhook chỉ cần gọi cùng
  bước xác nhận này với số tiền đã về.
- VietQR.vn: có API báo giao dịch, nhưng chỉ nối được MB và BIDV, dùng thử một tháng, tài liệu không ghi phí sau đó.
- Chờ xác nhận rồi mới trừ nợ: người đã trả vẫn thấy mình nợ và có thể bị nhắc, chỉ vì người nhận chưa mở app.

## Hệ quả

- Người nhận không xác nhận thì lần trả chờ mãi, số nợ vẫn được trừ. App không tự nhắc thêm.
- App tin số người nhận gõ. Hai bên không đồng ý thì tự nói chuyện; cả hai đều thấy dòng báo và hoàn tác được.
