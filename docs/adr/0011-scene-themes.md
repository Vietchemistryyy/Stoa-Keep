# ADR-0011: Cảnh nền theo mùa và ngày lễ, tự tính âm lịch

- Trạng thái: Đề xuất
- Ngày: 2026-12-22

## Bối cảnh

Cảnh nền của toàn app cần tự đổi theo mùa và theo ngày lễ ở Việt Nam. Tết, Giỗ Tổ, Vu Lan và Trung thu
theo âm lịch nên mỗi năm rơi vào một ngày dương khác nhau. Admin cần xem được lịch cả năm, bật tắt từng
chủ đề, chỉnh số ngày và chọn một chủ đề cho mọi người.

## Quyết định

- Chỉ có một cảnh dùng chung. Mỗi chủ đề là một lớp phủ gồm ba phần: tên, lời chào và ngày
  trong `core/scene_themes.py`, hình trong `web/templates/scenes/<key>.html`, màu và chuyển động trong
  `web/static/scene-themes.css`. Test kiểm tra chủ đề nào cũng có đủ ba phần. Tranh nhỏ trên trang
  quản trị và dây trang trí ở các ô nội dung dùng lại chính những hình đó, nên không phải vẽ riêng.
- Lời chào là chữ khắc trên đá của cảnh: trên xà ở trang có hàng cột, trên bậc thềm ở các trang còn lại,
  nên không che tiêu đề hay cột chi tiêu. Tối đa 24 ký tự để vừa thanh xà trên điện thoại.
- Chuyển động chỉ dùng CSS với `transform` và `opacity`, nằm sau chữ, và tắt khi người dùng chọn giảm
  chuyển động.
- Cuộc trò chuyện cũng có cảnh này ở sau các tin (`groups/_chat_scene.html`), dùng lại đúng hình và hạt bay của chủ
  đề. Cảnh được phủ một lớp màu của khung chat, và chữ không nằm trong bong bóng có nền mờ riêng, để chủ đề nào, sáng
  hay tối, cũng đọc được.
- Danh sách chủ đề và lịch mặc định nằm trong code. Database chỉ lưu những gì admin đã đổi
  (`scene_theme_setting`) và chủ đề admin đang chọn cho mọi người (`scene_theme_choice`).
- Hai dịp trùng ngày thì dịp có `importance` lớn hơn được hiện, ví dụ Tết trước Valentine. Không có dịp
  nào thì hiện mùa.
- Ngày tính theo giờ Việt Nam và đổi lúc nửa đêm, không theo ngày logic (ADR-0006), vì ngày lễ là của
  chung mọi người.
- Âm lịch tự tính theo thuật toán của Hồ Ngọc Đức ở múi giờ UTC+7, kiểm tra bằng các ngày đã công bố.
- Xem thử chỉ đặt một cookie trên trình duyệt của admin, người khác không bị ảnh hưởng.
- Thao tác của admin ghi vào `admin_action`, cột `detail` nói rõ chủ đề và số ngày.

## Phương án đã cân nhắc

- Thư viện âm lịch Trung Quốc: sai ở những năm hai nước ăn Tết khác ngày (1985, 2007, 2030).
- Bảng ngày lễ nhập tay: phải nhớ cập nhật mỗi năm.
- Mỗi dịp một trang nền riêng: sửa bố cục một lần phải sửa ở 18 chỗ.

## Hệ quả

- Thêm một dịp không cần migration, chỉ thêm ba phần ở trên.
- Mỗi lần mở trang có thêm hai truy vấn nhỏ để đọc lựa chọn của admin.
- Công thức âm lịch chỉ dùng cho năm 1900 tới 2100.
