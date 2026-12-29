# ADR-0027: Thông báo ngoài trang bằng Web Push, máy chủ tự ký và gửi

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

Chuông trong app (ADR-0020) chỉ có tác dụng khi đang nhìn vào trang. Người dùng muốn tin mới bật ra và kêu như Teams,
kể cả khi đang ở thẻ khác. Nếu để thẻ bị ẩn hỏi máy chủ liên tục thì Neon Free hết giờ chạy sau khoảng 17 ngày
(ADR-0016), mà đóng trang thì vẫn không báo được.

## Quyết định

- Dùng Web Push: có tin mới thì máy chủ giao cho dịch vụ thông báo của hãng trình duyệt (Google, Mozilla, Apple,
  Microsoft), dịch vụ đó đánh thức service worker trên máy người dùng. Không có tin thì không tốn gì.
- Thông báo chỉ nói ai vừa nhắn hoặc nhóm nào có tin. Ai tự bật "Hiện nội dung tin" mới thấy 140 ký tự đầu của tin.
  Lúc đầu nội dung hiện sẵn, và người dùng góp ý là bị lộ tin (2026-12-25). Thông báo được mã hóa bằng khóa
  riêng của từng trình duyệt (RFC 8291), nên dịch vụ trung gian không đọc được.
- Khóa ký của app (VAPID) suy ra từ `STOA_SECRET_KEY`, không thêm biến môi trường. Đổi khóa đó thì trình duyệt
  tự đăng ký lại bằng khóa mới ở lần mở trang sau.
- Trình duyệt nhận thông báo được lưu ở `push_device`, gắn với phiên đăng nhập. Đăng xuất, đổi mật khẩu hay bị khóa thì
  phiên mất và máy đó ngừng nhận.
- Máy chủ chỉ gọi tới danh sách dịch vụ đã biết, vì địa chỉ do trình duyệt gửi lên và có thể bị giả.
- Gửi sau khi đã trả lời người nhắn (`BackgroundTasks`), không giữ kết nối database trong lúc gọi mạng.
- Chỉ hỏi quyền sau khi người dùng bấm nút bật. Hỏi ngay lúc mở trang thì nhiều người bấm chặn, và khi đã chặn trang
  không hỏi lại được.
- Tiếng kêu do đúng một cửa sổ phát; không cửa sổ nào phát được thì hệ điều hành kêu. Đang nhìn đúng cuộc trò chuyện
  thì không báo, trừ khi hai phút không ai đụng tới trang. Đọc ở đâu xong thì thông báo của mục đó tự đóng.
- Thông báo ở lại trên màn hình tới khi người dùng bấm, đóng hoặc đã đọc tin (`requireInteraction`), vì có góp ý là nó
  ẩn quá nhanh (2026-12-28). Mỗi cuộc trò chuyện chỉ giữ một thông báo. Trình duyệt không hỗ trợ thì ẩn theo cài đặt
  của máy. Thẻ báo tin mới trong trang tự ẩn sau 20 giây.
- Người dùng tự giảm bớt được mà không phải tắt hẳn: tạm im tới một giờ định trước trên mọi máy, tắt riêng từng cuộc
  trò chuyện, hoặc tắt tiếng. Các lựa chọn này chỉ ảnh hưởng thông báo ngoài trang, chuông vẫn đếm đủ.
  Máy chủ lọc trước khi gửi, nên nội dung bị ẩn không rời khỏi máy chủ.
- Chỉ báo việc do người khác làm và có liên quan tới người nhận. Khoản chi chung chỉ báo người trả và người có phần.

- Safari trên máy Mac và iPhone thu hồi quyền khi app nhận tin mà không hiện thông báo. Trên đó service worker luôn hiện,
  và tự đóng ngay nếu người dùng đang nhìn tin đó trong trang.
- Trình duyệt có thể tự bỏ đăng ký mà không báo. Mỗi lần mở trang app kiểm tra lại và đăng ký lại khi vẫn còn quyền; mất
  cả quyền thì mời bật lại. Mỗi ngày trình duyệt báo lại với máy chủ một lần.
- Mỗi máy phải bật một lần, nên lời mời nằm ở chỗ người dùng hay nhìn: đầu danh sách chat, chuông, menu tài khoản. Trang
  `/notifications` có nút gửi thử, nói thông báo dừng ở chặng nào và cách mở theo từng trình duyệt, hệ điều hành.

## Phương án đã cân nhắc

- Để thẻ bị ẩn tiếp tục hỏi máy chủ: đơn giản, nhưng giữ database thức và không báo được khi đóng trang.
- Thư viện `pywebpush`: làm sẵn cả việc gửi, nhưng kéo thêm `aiohttp` và `requests` trong khi app đã có `httpx2`. App chỉ
  dùng `http-ece` để mã hóa và `cryptography` để ký.
- Dịch vụ như OneSignal, Firebase SDK: phải nạp script ngoài và gửi dữ liệu người dùng cho bên thứ ba.

## Hệ quả

- Đóng trang vẫn nhận được, miễn là trình duyệt còn chạy. Tắt hẳn trình duyệt trên máy tính thì nhận khi mở lại, trong
  vòng một ngày, mỗi cuộc trò chuyện chỉ còn tin cuối. Điện thoại Android nhận được cả khi đã đóng trình duyệt.
- iPhone và iPad chỉ nhận được sau khi thêm app vào màn hình chính, nên app có `manifest.json`.
- Việc đến giờ mới báo, như sự kiện sắp diễn ra, chưa làm được: Render Free ngủ khi không ai dùng nên không có gì chạy
  đúng giờ.
- Dịch vụ trung gian biết lúc nào một trình duyệt có thông báo, dù không biết nội dung.
- Edge trên Windows chặn tạm một máy nhận quá nhiều thông báo trong thời gian ngắn (mã 406), không công bố giới hạn. App
  chỉ nói được lý do, không gửi lại.
- Brave tắt sẵn dịch vụ thông báo của Google, người dùng phải tự bật trong cài đặt của Brave.
