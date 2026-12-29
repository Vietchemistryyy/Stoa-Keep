# ADR-0047: Hóa đơn nhóm được ghim trong chat, số nợ tính theo từng cặp người

- Trạng thái: Đề xuất
- Ngày: 2026-12-25
- Thay thế một phần [ADR-0018](0018-group-expenses.md): cách chia, cách sửa và cách tính ai trả ai

## Bối cảnh

Người dùng nhóm thấy phần chi tiêu khó dùng. Chỉ chia đều được, trong khi hóa đơn thật thường mỗi người một món và
có giảm giá. Ghi sai thì phải xóa rồi ghi lại. Số nợ được bù trừ chung cả nhóm, nên có người phải trả cho một người
chưa từng trả gì cho mình, và app không giải thích được vì sao.

## Quyết định

- Ghi một khoản thì cuộc trò chuyện chỉ có một dòng báo, bấm vào mở cả hóa đơn (`group_message.expense_id`). Hóa đơn
  được ghim dưới tên nhóm với riêng những người chưa xong phần mình, xong thì tự mất (#268). Bản đầu hiện cả tờ hóa
  đơn trong chat: vài tin là trôi mất, mà nhiều hóa đơn thì lấn hết chỗ nói chuyện. Lần trả nợ cũng có một dòng báo,
  mở ra thì hoàn tác được.
- Chữ trên màn hình dùng ba từ: "trả trước" là trả cho cửa hàng, "trả lại" là trả cho người đã trả trước, "nợ" là phần
  còn lại. Trước đó chữ "trả" dùng cho cả hai việc nên khó hiểu.
- Hai cách chia: đều, hoặc mỗi người một số tiền. Cách sau chia số thực trả theo tỉ lệ tiền món, đồng lẻ về người bị làm
  tròn xuống nhiều nhất, nên tổng luôn đúng (ADR-0005). Tiền món được lưu lại để mở form sửa.
- Lúc đầu có thêm cách "Tự nhập", tổng phải khớp số đã trả. Người dùng không phân biệt được với "Theo món", mà khi
  tổng khớp thì hai cách cho cùng kết quả, nên bỏ (#261). Khoản đã lưu là `exact` được đọc như tiền từng người. Đổi
  lại, tổng không khớp không còn bị từ chối; form nói rõ phần chênh được coi là giảm giá hay phụ thu.
- Số nợ tính riêng giữa hai người. Trả một người thì trừ luôn phần họ đang nợ lại, hoặc chọn trả đủ, không trừ. Số
  tiền phải khớp với số tính lại trong lúc khóa nhóm, như ADR-0018.
- Trả một phần được (#289): số thực trả nhỏ hơn số nợ, phần còn lại vẫn nợ. Lần trả này không gắn với hóa đơn nào, nên
  các hóa đơn vẫn để chưa trả tới khi trả hết, và màn hình ghi "chưa trả đủ" thay cho số tiền còn chờ của từng hóa đơn.
  Không tự chia số đã trả vào từng hóa đơn vì người dùng không chọn trả cho hóa đơn nào. Đã trả một phần thì không còn
  lựa chọn trả riêng từng bên.
- Số nợ vẫn chỉ cộng từ phần chia. `settled_at` và `settlement_id` ghi hóa đơn nào đã được lần trả nào bao gồm, chỉ
  để hiện. Phần chênh giữa số nợ và các hóa đơn còn mở hiện thành một dòng "từ trước".
- Sửa số tiền của một phần đã trả thì phần đó mở lại, số đã trả vẫn được trừ nên chỉ còn phải trả phần chênh. Hoàn tác một lần trả thì các hóa đơn nó bao gồm mở lại.
- Mọi thành viên xem được bảng ai nợ ai của cả nhóm (#250), mỗi cặp người một dòng đã trừ qua lại. Họ vốn đã thấy mọi
  hóa đơn và ai đã trả, nên bảng không lộ thêm gì. Chỉ hai người trong cặp mới ghi được là đã trả.
- Hóa đơn thuộc về người đã trả tiền: chỉ họ ghi, sửa và xóa được (#265). Trước đó người khác ghi hộ được và trưởng
  nhóm sửa được, tức là một người đổi được món nợ giữa hai người khác. Lần trả nợ thì một trong hai bên ghi là đủ, và
  cả hai bên đều hoàn tác được, để chủ nợ có cách phản đối khi chưa nhận tiền.
- Màn chi tiêu nhóm chỉ có bảng ai nợ ai và sổ hóa đơn. Hàng của người xem đứng trước và có nút; mã QR và cách tính nằm
  trong tấm mở ra khi bấm. App chỉ ghi lại, không gợi ý ai nên trả bữa sau hay nên tạo hóa đơn nào. Các gợi ý đó từng
  có, và người dùng phản đối vì đây là chỗ quản lý chi tiêu, không phải chỗ quyết định thay họ.
- Tài khoản nhận tiền thêm và đổi được ngay trên màn này. Khi chỉ có ở Hồ sơ thì không ai tìm ra.
- Nhắc là một lần bấm gửi thông báo riêng tới từng người đang nợ mình, không hiện trong chat để không ai bị nêu tên trước
  nhóm. Mỗi người nhắc được một lần mỗi 24 giờ trong một nhóm (`group_membership.debts_reminded_at`), tính cho cả nhóm
  chứ không cho từng người nợ, để không thành quấy rầy.
- Form hóa đơn là một màn duy nhất: số tiền, tên, chia với ai; phần mỗi người hiện cạnh nút lưu. Bản trước chia thành ba
  câu hỏi có số thứ tự, kèm bàn phím số và tờ hóa đơn xem trước. Người dùng thấy rối vì cùng một con số hiện ở nhiều chỗ.
- Khoản có từ trước được đánh dấu `is_netted_in_group` và vẫn bù trừ chung cả nhóm. Nhờ vậy nâng cấp không đổi số nợ
  của ai. Giá trị mặc định trong database là `true`, để khoản do bản cũ ghi trong lúc deploy cũng được tính như cũ.

## Phương án đã cân nhắc

- Đổi luôn khoản cũ sang tính theo cặp: những lần đã trả theo gợi ý cũ có thể giữa hai người không có hóa đơn chung,
  đổi sang thì sinh ra nợ vòng tròn dù mọi người đã xong.
- Giữ bù trừ chung cả nhóm cho mọi khoản: ít lần chuyển hơn, nhưng không nói được ai đã trả hóa đơn nào.
- Tính "đã trả" từ số dư, không lưu gì thêm: không biết lần trả thuộc về hóa đơn nào khi có nhiều hóa đơn.

## Hệ quả

- Nhóm có thể cần nhiều lần chuyển hơn so với bù trừ chung.
- Khoản cũ không hiện ai đã trả và không được ghim; vẫn xem và sửa được ở trang Chi tiêu nhóm.
- Lùi migration thì mất cách chia, tiền món và dấu đã trả; số tiền từng người vẫn còn, và số nợ lại bù trừ chung.
