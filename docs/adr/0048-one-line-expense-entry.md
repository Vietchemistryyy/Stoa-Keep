# ADR-0048: Ghi khoản chi bằng một dòng, tách bằng quy tắc

- Trạng thái: Đề xuất
- Ngày: 2026-12-28

## Bối cảnh

Form cũ có bốn ô và nằm dưới phần tranh đầu trang, nên trên điện thoại phải cuộn rồi bấm nhiều lần mới ghi được
một khoản. Người dùng chọn hướng "Gõ một dòng": gõ `bún bò 45k hôm qua` là xong (#246).

## Quyết định

- `quick_entry.py` tách số tiền và ngày bằng biểu thức chính quy, phần còn lại là ghi chú.
- Số tiền không rõ thì báo lại, không tự chọn: không thấy số nào, có hai số tiền, hoặc số trơn dưới 1.000 đồng.
  Số có đơn vị (`45k`, `1tr2`, `45.000đ`) thắng số trơn, nên "2 ly cà phê 58k" là 58.000 đồng.
- Cách đọc số tiền nằm ở `parse_amount_minor` trong `core/money.py`, dùng chung với các ô số tiền. Sau `k`, dấu có
  đúng 3 chữ số theo sau là dấu hàng nghìn (`4.500k` là 4,5 triệu); sau `tr` và `tỷ` thì đó là phần lẻ.
- Ngày không ghi năm luôn là lần gần nhất đã qua. Ghi cho ngày sắp tới thì gõ đủ năm hoặc chọn trên lịch.
- Danh mục đoán theo thứ tự: khoản cùng tên ghi gần nhất, tên danh mục có trong ghi chú, từ quen thuộc của danh mục có
  sẵn, cuối cùng là "Khác". Người dùng đổi danh mục một lần thì lần sau app theo lựa chọn đó.
- Máy chủ tách cả lúc xem trước lẫn lúc ghi, bằng cùng một hàm, nên hai bên không lệch nhau và không có JavaScript vẫn
  ghi được. Câu báo sau khi ghi nói rõ đã ghi vào danh mục nào.
- Tìm khoản cũ so chữ trong Python như ADR-0023.

## Phương án đã cân nhắc

- Gọi AI để hiểu dòng gõ: hiểu được nhiều cách viết hơn, nhưng chậm, tốn tiền mỗi lần ghi và phải gửi ghi chú ra ngoài.
  Nhà cung cấp AI cũng chưa chốt (#22).
- Tách bằng JavaScript trong trình duyệt: xem trước nhanh hơn một chút, nhưng phải giữ hai bản quy tắc giống nhau.

## Hệ quả

- Danh mục có thể bị đoán sai với từ lạ hoặc từ nhiều nghĩa. Người dùng thấy phần xem trước và đổi được trước khi ghi.
- Mỗi lần ngừng gõ là một yêu cầu tới máy chủ, đọc tối đa 1.000 ghi chú gần nhất của người đó.
- Một dòng chỉ ghi được một khoản.
