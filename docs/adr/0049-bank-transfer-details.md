# ADR-0049: Tài khoản nhận tiền, mã VietQR và mở app ngân hàng

- Trạng thái: Đề xuất
- Ngày: 2026-12-28

## Bối cảnh

App tính ai nợ ai nhưng người trả phải tự hỏi số tài khoản. Người dùng muốn có mã QR, và trên điện thoại bấm là nhảy
sang app ngân hàng (#267). Việt Nam không có một link chung mở được mọi app ngân hàng kèm sẵn thông tin chuyển khoản.

## Quyết định

- Mỗi người lưu nhiều nhất một tài khoản trong bảng `user_bank_account`. Số tài khoản và tên chủ dùng `EncryptedText`
  (ADR-0031). Không giải mã được thì coi như chưa có tài khoản.
- Chỉ người đang phải trả xem được, trong tấm trả tiền. Hết nợ thì không xem được nữa.
- Chủ tài khoản thấy mã của mình ngay lúc gõ, chưa cần lưu, để tự quét thử (#287). Mã này chưa có số tiền. Ở khoản người
  khác nợ mình thì mã có sẵn số tiền, để đưa người kia quét. Số tài khoản đang gõ gửi bằng `POST` nên không vào nhật ký.
- App tự tạo nội dung VietQR (chuẩn EMVCo của NAPAS) và vẽ ảnh bằng `segno`, thư viện thuần Python không kéo theo thư
  viện khác. Số tiền là số còn phải trả sau khi trừ qua lại.
- Nút mở app dùng link `dl.vietqr.io` của VietQR (Casso), chỉ cho 5 app mà VietQR ghi là tự điền được ngày 28/12/2026: MB
  Bank, VietinBank, BIDV, ACB, OCB. App khác thì lưu ảnh QR rồi quét từ thư viện ảnh.
- Bấm nút thì VietQR nhận số tài khoản, số tiền, nội dung và địa chỉ để quay lại app. Tên chủ tài khoản không gửi. Chỗ bấm
  và trang quyền riêng tư nói rõ điều này.

## Phương án đã cân nhắc

- Ảnh QR từ `img.vietqr.io`: ít code hơn, nhưng số tài khoản bị gửi ra ngoài mỗi lần mở, kể cả khi không ai bấm gì.
- Tạo mã trong trình duyệt lúc gõ: không phải hỏi máy chủ, nhưng phải giữ hai bản cách tạo mã và thêm một thư viện.
- Tự hiện tên chủ từ số tài khoản: cần dịch vụ tra cứu có tính phí và phải gửi số tài khoản cho họ.
- Cho tải lên ảnh QR có sẵn: ảnh không có số tiền, và phải thêm thư viện đọc mã để biết trong đó có gì.
- Mở app khác bằng link chỉ mở app, không điền sẵn: người trả vẫn phải quay lại lấy mã, nên lưu ảnh trước là đủ.

## Hệ quả

- App không biết tiền đã về hay chưa. Người trả vẫn bấm "Mình đã chuyển".
- App không kiểm tra được số tài khoản có thật. Người trả so tên chủ tài khoản với tên hiện trong app ngân hàng.
- Danh sách ngân hàng và 5 app là bản chép tay, phải tự cập nhật. VietQR đổi hoặc ngừng link thì nút hỏng, mã QR vẫn dùng
  được. VietQR giới hạn 5 lần mở mỗi phút cho một địa chỉ IP.
- Chỉ người đã trả tiền mới ghi được hóa đơn, nên không ai tự tạo được khoản nợ để xem tài khoản của người khác. Nới quy
  tắc đó thì phải xem lại chỗ này.
