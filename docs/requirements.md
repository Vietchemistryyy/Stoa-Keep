# Requirements

Tài liệu này trả lời câu hỏi "app phải làm gì và tốt tới mức nào". Cách làm (kiến trúc, dữ liệu,
luồng) nằm trong [system-design.md](system-design.md). Hai tài liệu đi cùng nhau: mỗi yêu cầu ở đây
có mã (ví dụ `EXP-01`) để bản thiết kế và issue trỏ ngược về.

> **Kiến thức: vì sao đánh mã cho yêu cầu?** Đây là *traceability* (truy vết). Khi một issue ghi
> "làm EXP-03" và test ghi "kiểm tra EXP-03", ta biết yêu cầu nào đã có code, có test, và khi đổi
> yêu cầu thì biết phải sửa chỗ nào. Dự án lớn dùng công cụ riêng; dự án nhỏ chỉ cần mã nhất quán.

- Trạng thái: Bản nháp, chờ chủ dự án duyệt
- Ngày: 2026-12-17

## 1. Tầm nhìn

Stoa Keep là nơi mỗi tối người dùng ngồi lại 10 phút với chính mình: xem hôm nay đã tiêu gì, đã làm
gì, viết vài dòng suy ngẫm theo ba câu hỏi của Seneca, rồi chọn việc cho ngày mai.

Điểm khác với một app chi tiêu hay app to-do thông thường: ba phần không đứng riêng, chúng gặp nhau
ở **Tổng kết cuối ngày**. Mọi yêu cầu bên dưới nên được cân theo câu hỏi: nó có giúp nghi thức buổi
tối nhanh hơn, nhẹ hơn, thật hơn không?

## 2. Người dùng

| Vai trò | Mô tả | Giai đoạn |
|---|---|---|
| Chủ app | Một người, dùng chủ yếu trên điện thoại buổi tối và trên laptop ban ngày | Từ Sprint 1 |
| Người dùng khác | Người tự tạo tài khoản khi đăng ký được bật, dữ liệu tách biệt hoàn toàn, trừ những gì họ gửi vào nhóm mình tham gia (GRP-01) | Đã đăng ký và đổi mật khẩu được; quên mật khẩu hoặc muốn xóa tài khoản thì nhờ admin; đăng ký phải nhập mã gửi qua email (CORE-15) |
| Admin | Tài khoản được nâng quyền bằng lệnh trên máy chủ, đăng nhập như bình thường. Quản lý tài khoản và việc đăng ký; không có trang nào cho xem dữ liệu của người khác | Từ Sprint 1 |

Hệ quả thiết kế quan trọng nhất của bảng này: dù chỉ có một user, **mọi dữ liệu nghiệp vụ đều thuộc
về một user** (xem [ADR-0007](adr/0007-data-ownership-and-identifiers.md)). Thêm cột `user_id` từ đầu
gần như miễn phí; thêm sau khi đã có dữ liệu thật thì tốn một lần migration rủi ro.

## 3. Phạm vi và thứ tự ưu tiên

Mức ưu tiên dùng **MoSCoW**: *Must* (thiếu thì không ra mắt), *Should* (nên có trong đợt này),
*Could* (có thì tốt), *Won't* (cố ý chưa làm lần này).

> **Kiến thức: vì sao cần mục "Won't"?** Ghi rõ điều *không* làm cũng là một quyết định. Nó chặn
> phạm vi phình dần (*scope creep*) và giúp lúc review biết một thiếu sót là cố ý hay bị quên.

### 3.1. Chi tiêu (module `expenses`)

| Mã | Yêu cầu | Ưu tiên |
|---|---|---|
| EXP-01 | Ghi một khoản chi trong dưới 10 giây trên điện thoại bằng một dòng như `bún bò 45k hôm qua`: app tự hiểu số tiền, ngày, ghi chú và đoán danh mục, cho xem trước và đổi được trước khi ghi (ADR-0048). Khoản hay ghi bấm là điền sẵn; ngày mặc định là "hôm nay" theo ngày logic (xem `CORE-03`) | Must |
| EXP-02 | Sửa, xóa khoản chi ngay trên danh sách, không rời trang; xóa xong hoàn tác được trong 10 giây (không có JavaScript thì hỏi xác nhận trước) | Must |
| EXP-03 | Có sẵn bộ danh mục khi tạo user: không đổi tên hay xóa được, chỉ ẩn được với riêng mình; "Khác" luôn ở cuối và không ẩn được. Mỗi danh mục có một hình và màu đi kèm. Người dùng thêm danh mục riêng, chọn hình, đổi tên, ẩn và xóa được danh mục mình thêm. Xóa danh mục còn khoản chi thì phải chọn danh mục nhận chúng; khoản chi không bao giờ bị xóa theo | Must |
| EXP-04 | Danh sách khoản chi theo ngày và theo tháng, có tổng; xem riêng một danh mục trong tháng, tìm khoản cũ ở mọi tháng, gõ không dấu cũng ra | Must |
| EXP-05 | Thống kê tháng theo danh mục (tổng và tỷ lệ), so sánh với tháng trước | Should |
| EXP-06 | Ngân sách tháng cho từng danh mục, cảnh báo khi vượt 80% và 100% | Could |
| EXP-07 | Tiền tệ khác VND (ghi đúng loại tiền, chưa quy đổi) | Could |
| EXP-08 | Ghi thu nhập, nhiều ví/tài khoản, quy đổi tỷ giá, nhập sao kê ngân hàng | Won't |

### 3.2. Suy ngẫm (module `reflection`)

| Mã | Yêu cầu | Ưu tiên |
|---|---|---|
| REF-01 | Mỗi ngày logic có tối đa một bài suy ngẫm, gồm ba câu hỏi của Seneca (làm tốt điều gì, chưa tốt điều gì, mai làm khác điều gì) và một ô viết tự do | Must |
| REF-02 | Tự lưu nháp khi đang gõ, không mất chữ khi mất mạng hay đóng tab giữa chừng | Must |
| REF-03 | Ghi tâm trạng trong ngày theo thang 1 đến 5 (tùy chọn) | Should |
| REF-04 | Xem lại bài cũ theo lịch; xem "ngày này năm trước" | Should |
| REF-05 | Sửa trên hai thiết bị cùng lúc không âm thầm ghi đè nhau (xem mục 5.7 của system design) | Should |
| REF-06 | Tìm kiếm toàn văn trong các bài cũ, gõ không dấu vẫn tìm được | Could |
| REF-07 | AI gợi ý suy ngẫm từ bài viết và số liệu trong ngày; chỉ chạy khi người dùng bấm, không tự gửi | Could, phụ thuộc #22 |
| REF-08 | Chia sẻ bài viết công khai, mạng xã hội | Won't |

### 3.3. Lịch trình (module `schedule`)

| Mã | Yêu cầu | Ưu tiên |
|---|---|---|
| SCH-01 | Việc cần làm: tiêu đề, ghi chú, hạn chót (tùy chọn), trạng thái (cần làm, xong, bỏ) | Must |
| SCH-02 | Chọn việc cho một ngày cụ thể ("kế hoạch ngày mai"), tách khỏi hạn chót | Must |
| SCH-03 | Việc chưa xong của hôm qua hiện ra để chọn: dời sang hôm nay, đổi ngày, hoặc bỏ | Must |
| SCH-04 | Sự kiện có giờ bắt đầu, kết thúc hoặc cả ngày; xem theo ngày và tuần | Should |
| SCH-05 | Sự kiện lặp lại (hằng ngày, hằng tuần vào các thứ, hằng tháng), sửa hoặc hủy một lần lặp riêng lẻ | Should |
| SCH-06 | Việc lặp lại (thói quen) | Could |
| SCH-07 | Nhắc việc qua thông báo, đồng bộ Google Calendar | Won't |

### 3.4. Tổng kết cuối ngày (trang `review`)

| Mã | Yêu cầu | Ưu tiên |
|---|---|---|
| REV-01 | Một trang gom: tổng chi và các khoản chi trong ngày, việc đã xong và chưa xong, sự kiện đã qua | Must |
| REV-02 | Ngay trên trang đó viết suy ngẫm (REF-01) và chọn việc cho ngày mai (SCH-02) | Must |
| REV-03 | Mỗi phần trên trang lỗi thì chỉ phần đó báo lỗi, các phần khác vẫn dùng được | Must |
| REV-04 | Xem lại tổng kết của một ngày bất kỳ trong quá khứ | Should |
| REV-05 | Tổng kết tuần và tháng | Could |

### 3.5. Nhóm, đang thử nghiệm (module `groups`)

| Mã | Yêu cầu | Ưu tiên |
|---|---|---|
| GRP-01 | Tạo nhóm và chọn người ngay lúc tạo, từ bạn bè hoặc tìm bằng tên, email; thêm người sau cũng được. Trưởng nhóm là người vào sớm nhất hoặc người được trao vai trò, thêm và mời người ra; ai cũng đổi được tên nhóm và ảnh nhóm; ai cũng tự rời được; người cuối cùng rời đi thì nhóm bị xóa. Tối đa 30 người mỗi nhóm, 20 nhóm mỗi người (ADR-0016, ADR-0030) | Should |
| GRP-02 | Nhắn tin trong nhóm, tin mới tự hiện sau vài giây; sửa, xóa được tin của mình; trả lời được một tin cụ thể. Rê chuột vào tin thì hiện bốn cảm xúc nhanh, sửa, trả lời, và mục ba chấm gồm ghim, chuyển tiếp, sao chép, dịch, xóa; điện thoại nhấn giữ tin để có cùng các lựa chọn. Chọn được nhiều tin của mình để xóa một lần (#213). Tin đã xóa mất hẳn nội dung và để lại ô "Tin nhắn đã thu hồi" ở đúng chỗ cũ. Tin đã sửa và tin chuyển tiếp có nhãn, không ai xem lại được nội dung cũ (ADR-0041). Dịch sang tiếng Việt chỉ có khi trình duyệt có sẵn bộ dịch (ADR-0042). Mỗi tin có ảnh và tên người gửi, kể cả của mình; có vạch chia ngày. Điện thoại vào Chat thấy danh sách, máy tính mở lại cuộc gần nhất và phủ kín bề ngang màn hình (ADR-0038, #180). Trên máy tính, phần thông tin là cột bên phải, ẩn sẵn và chỉ mở khi bấm tên cuộc trò chuyện hoặc nút thông tin. Dưới tin cuối mỗi người đã xem có ảnh nhỏ của họ, tối đa ba ảnh mỗi chỗ, bấm vào thấy đủ tên (ADR-0039, #187). Tối đa 2.000 ký tự mỗi tin, 20 tin mỗi phút | Should |
| GRP-03 | Gửi một ảnh hoặc GIF trong mỗi tin, tối đa 500 KB; ảnh nặng hơn được trình duyệt tự thu nhỏ, GIF tối đa 800 x 800 điểm. Giới hạn hiện khi đang chọn ảnh, vượt thì báo file nặng bao nhiêu. Mỗi người lưu tối đa 30 MB, cả app 300 MB; chỉ người trong nhóm tải được (ADR-0017) | Should |
| GRP-04 | Thả cảm xúc vào tin và chèn `:tên:` vào chữ, bằng 14 emoji có sẵn hoặc emoji trong kho chung do mọi người thêm, dùng được cả trong chat riêng (ADR-0040); rê chuột vào emoji là thấy tên ngay; bấm cảm xúc để xem ai đã thả. Gõ `:)`, `T_T`, `<3`... thì tự đổi thành emoji, `:))))` chỉ đổi `:)` đầu và giữ các dấu ngoặc còn lại; Backspace ngay sau đó trả lại chữ. Mỗi người thêm tối đa 50 emoji; ảnh tối đa 500 KB, được thu về 96 điểm; GIF tối đa 128 KB, 256 x 256 điểm; dung lượng tính chung với GRP-03 | Could |
| GRP-05 | Ghi khoản chi chung thành hóa đơn, báo một dòng trong cuộc trò chuyện và ghim tới khi trả xong (#268), chia đều hoặc mỗi người một số tiền, phần giảm giá hay phụ thu tự chia theo (#261); chỉ người đã trả tiền ghi, sửa và xóa được hóa đơn (#265); bỏ chọn người không trả rồi mới nhập tiền; xem mình trả ai, ai trả mình, bảng ai nợ ai của cả nhóm (#250) và đánh dấu đã trả đủ hoặc một phần (#289); người nhận xác nhận số thực nhận, thiếu thì phần thiếu vẫn là nợ (#293, ADR-0053); màn chi tiêu nhóm có bảng ai nợ ai, sổ hóa đơn, chỗ thêm tài khoản nhận tiền và nút nhắc người nợ mình (mỗi ngày một lần), không gợi ý thay người dùng (#277). Chỉ dùng VND, tối đa 1 tỷ đồng mỗi khoản (ADR-0018, ADR-0047) | Could |
| GRP-06 | Kết bạn: gửi, rút, đồng ý, từ chối lời mời, hủy kết bạn; lời mời báo trên chuông và ngoài trang. Nhắn riêng được với mọi người trong app, không cần là bạn bè; bấm ảnh đại diện hoặc tên được nhắc trong chat, hoặc rê chuột vào trên máy tính, để mở thẻ có nút nhắn riêng và kết bạn. Người không chung nhóm thì tìm bằng phần đầu email hoặc tên ở mục Bạn bè hoặc ở ô tìm của Chat, kết quả có sẵn nút kết bạn (ADR-0046, #218, #222). Tối đa 50 lời mời đang chờ (ADR-0022, ADR-0034, #174) | Should |
| GRP-07 | Tìm tin nhắn trong một cuộc trò chuyện, không cần gõ dấu; xem lại ảnh và GIF đã gửi. Chỉ thấy những tin mình đọc được (#180) | Could |
| GRP-08 | Nhận tiền trả nợ: lưu một tài khoản ngân hàng ở Hồ sơ, người đang phải trả thấy mã QR có sẵn số tiền và chép được số tài khoản; trên điện thoại mở được app ngân hàng điền sẵn với 5 ngân hàng, ngân hàng khác thì lưu ảnh QR để quét (ADR-0049, #267) | Could |
| GRP-09 | Chặn một người từ thẻ cá nhân, từ phần thông tin của chat riêng hoặc từ lời mời kết bạn; hai người không nhắn riêng, mời kết bạn, tìm thấy hay thêm nhau vào nhóm được nữa. Người bị chặn không được báo. Xem danh sách đã chặn và bỏ chặn ở mục Bạn bè. Nhóm chung không đổi (ADR-0051, #288) | Should |

### 3.6. Yêu cầu chung (thuộc `core`)

| Mã | Yêu cầu | Ưu tiên |
|---|---|---|
| CORE-01 | Phải đăng nhập mới xem được dữ liệu; khách chỉ mở được trang mở đầu, đăng nhập, đăng ký và `/health` (#17) | Must |
| CORE-02 | Mọi thời điểm lưu theo UTC, hiển thị theo múi giờ của user (#16) | Must |
| CORE-03 | "Hôm nay" là **ngày logic**: một ngày kết thúc lúc 4 giờ sáng hôm sau (giờ cắt ngày chỉnh được) | Must |
| CORE-04 | Tải toàn bộ dữ liệu của mình tại `/profile`: một file zip gồm JSON, CSV và ảnh. Trong nhóm chỉ có phần của chính mình (ADR-0024) | Should |
| CORE-05 | Giao diện tiếng Việt, dùng tốt trên màn hình điện thoại 360px | Must |
| CORE-07 | Khách tự tạo tài khoản tại `/signup`; bật tắt bằng `STOA_SIGNUP_ENABLED`, mặc định tắt ở production; admin đã chọn ở `/admin` thì theo lựa chọn đó | Must |
| CORE-08 | Admin quản lý tài khoản tại `/admin`: đặt lại mật khẩu, khóa, mở khóa, xóa, bật tắt đăng ký, xem thống kê và nhật ký thao tác; người khác nhận 404. Chỉ nâng quyền được bằng lệnh `stoa-keep grant-admin`, không làm được trên web (ADR-0010) | Must |
| CORE-09 | Người dùng tự đổi mật khẩu tại `/password`; đang dùng mật khẩu tạm thì phải đổi trước khi vào trang khác | Must |
| CORE-10 | Cảnh nền tự đổi theo mùa và ngày lễ theo giờ Việt Nam, kể cả ngày âm lịch. Admin xem lịch cả năm, bật tắt, chỉnh số ngày, xem thử và chọn một chủ đề cho mọi người tại `/admin/scenes` (ADR-0011) | Should |
| CORE-11 | Người dùng đổi tên hiển thị và ảnh đại diện tại `/profile`, lưu cả hai bằng một nút; ảnh cắt được trước khi lưu, bạn bè và người cùng cuộc trò chuyện cũng xem được (ADR-0038). Bấm vào ảnh ở đầu trang để mở menu tài khoản (ADR-0012) | Should |
| CORE-12 | Giới hạn thử mật khẩu ở trang đăng nhập trong 15 phút: 5 lần mỗi IP; 10 lần mỗi email từ thiết bị lạ; thiết bị từng đăng nhập đúng tài khoản đó có 5 lần riêng (ADR-0014) | Must |
| CORE-13 | Bỏ không dùng app quá 14 ngày thì thiết bị đó tự đăng xuất; mỗi lần dùng thì đếm lại từ đầu, đổi được bằng `STOA_SESSION_DAYS` | Must |
| CORE-14 | Người dùng gửi góp ý (ý tưởng, báo lỗi, chuyện khác) tại `/feedback`, xem lại góp ý của mình và biết cái nào đã xử lý; tối đa 20 góp ý trong 24 giờ. Admin đọc và đánh dấu tại `/admin/feedback` (#88) | Should |
| CORE-15 | Đăng ký phải nhập mã 6 số gửi tới email rồi tài khoản mới được tạo; tạo xong thì nhận thư chào mừng. Mã dùng được 15 phút, tối đa 5 mã mỗi email mỗi giờ. Máy chủ chưa cấu hình gửi thư thì bỏ qua bước này (ADR-0019) | Must |
| CORE-16 | Người dùng chọn giao diện sáng, tối hoặc theo máy, chủ đề cảnh nền riêng, chữ lớn và cảnh đứng yên tại `/profile`; tự lưu và theo tài khoản (ADR-0025) | Should |
| CORE-17 | Góc riêng tại `/profile`: tự khắc một câu tối đa 24 ký tự lên cảnh nền, xem chặng đường của mình cùng app, chọn giờ bắt đầu ngày mới (#148) | Could |
| CORE-18 | Quên mật khẩu thì tự đặt lại tại `/forgot-password` bằng mã gửi qua email, dùng được khi email đã xác minh. Tài khoản có từ trước xác minh email tại `/profile`. Trang không để lộ email nào có tài khoản (ADR-0032, #169) | Should |
| CORE-19 | Chữ và ảnh trong chat được mã hóa trước khi lưu, khóa nằm ngoài database; chưa đặt khóa thì app vẫn chạy và lưu như cũ (ADR-0031) | Should |
| CORE-20 | Đăng nhập và đăng ký bằng tài khoản Google, bên cạnh email và mật khẩu. Tài khoản cũ chưa xác minh email phải nhập mật khẩu một lần để nối. Máy chủ chưa có khóa Google thì không hiện nút. Trang `/privacy` và `/terms` mở cho mọi người (ADR-0033, #167) | Should |
| CORE-06 | Người dùng tự xóa tài khoản và toàn bộ dữ liệu của mình | Won't (khi có nhiều user) |
| CORE-21 | Bài suy ngẫm và mức tâm trạng, số tiền, ghi chú và tên danh mục chi tiêu, việc cần làm và tên sự kiện được mã hóa trước khi lưu, cùng khóa với tin nhắn (ADR-0050) | Should |

## 4. Yêu cầu phi chức năng

Yêu cầu phi chức năng (*non-functional requirements*, NFR) mô tả app tốt tới mức nào. Mỗi dòng phải
**đo được**, nếu không thì không kiểm tra được là đã đạt hay chưa.

| Mã | Thuộc tính | Mục tiêu đo được | Ghi chú |
|---|---|---|---|
| NFR-01 | Hiệu năng | 95% request (p95) xử lý dưới 300 ms trên server, không tính lần thức dậy của Render Free | Đo bằng log thời gian xử lý |
| NFR-02 | Khởi động lạnh | Chấp nhận khoảng 1 phút trong tháng đầu (ADR-0003); xét lại cuối Sprint 2 | Đánh đổi lấy chi phí 0 |
| NFR-03 | Mất dữ liệu tối đa (RPO) | 24 giờ | Backup `pg_dump` hằng ngày (#11) |
| NFR-04 | Thời gian khôi phục (RTO) | 2 giờ | Diễn tập restore mỗi sprint |
| NFR-05 | Riêng tư | Nội dung suy ngẫm và ghi chú không bao giờ xuất hiện trong log, Sentry, hay gửi AI khi người dùng chưa bấm | Áp dụng cho cả thông báo lỗi |
| NFR-06 | Bảo mật | Không lỗi nào trong OWASP Top 10 ở mức dễ khai thác: CSRF, XSS, IDOR, brute-force đăng nhập | #15, #17, ADR-0007 |
| NFR-07 | Cô lập dữ liệu | Không truy vấn nào trả dữ liệu của user khác; có test tự động chứng minh | ADR-0007 |
| NFR-08 | Dung lượng | Dữ liệu một user dưới 10 MB/năm | Ước tính ở mục 3 của system design |
| NFR-09 | Khả năng bảo trì | Coverage test của `service.py` từ 80% trở lên; mọi migration có `downgrade` | #20 |
| NFR-10 | Tiếp cận | Dùng được bằng bàn phím; tương phản chữ đạt WCAG AA | |

> **Kiến thức: RPO và RTO.** *Recovery Point Objective* là lượng dữ liệu tối đa được phép mất (tính
> bằng thời gian từ bản backup cuối). *Recovery Time Objective* là thời gian tối đa để app chạy lại.
> Hai con số này quyết định chiến lược backup: RPO 24 giờ thì backup hằng ngày là đủ; RPO 5 phút thì
> phải dùng *point-in-time recovery* (lưu WAL liên tục), đắt và phức tạp hơn nhiều.

## 5. Câu hỏi còn mở

Các câu này ảnh hưởng tới thiết kế. Đề xuất mặc định đã được dùng trong bản thiết kế; nếu chủ dự án
chọn khác thì sửa tài liệu trước khi tách issue.

| # | Câu hỏi | Đề xuất mặc định |
|---|---|---|
| Q1 | Giờ cắt ngày logic là mấy giờ? | 4 giờ sáng |
| Q2 | Có cần ghi thu nhập trong đợt đầu không? | Không (EXP-08 là Won't) |
| Q3 | Session lưu phía server (thu hồi được) thay cho cookie ký sẵn như #17 đang ghi? | Có, xem mục 5.6 của system design |
| Q4 | Đăng nhập bằng email hay tên đăng nhập (#17)? | Email |
| Q5 | Xóa dữ liệu là xóa hẳn hay xóa mềm (vào thùng rác)? | Xóa hẳn, có xác nhận (khoản chi thì có "Hoàn tác") và backup |
