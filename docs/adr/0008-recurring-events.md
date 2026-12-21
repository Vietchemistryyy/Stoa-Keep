# ADR-0008: Sự kiện lặp lưu bằng quy tắc RRULE, tính khi đọc

- Trạng thái: Đề xuất
- Ngày: 2026-12-17

## Bối cảnh

SCH-05 cần sự kiện lặp hằng ngày, hằng tuần, hằng tháng, và sửa hoặc hủy một lần lặp riêng lẻ. Chuỗi
lặp có thể vô hạn.

## Quyết định

- Một dòng `schedule_event` cho cả chuỗi, cột `recurrence_rule` theo RFC 5545 (ví dụ
  `FREQ=WEEKLY;BYDAY=MO`) và `timezone` IANA.
- Các lần lặp được tính khi đọc bằng `dateutil.rrule`, theo giờ địa phương của sự kiện rồi đổi sang UTC.
- Ngoại lệ (hủy, dời giờ) lưu ở `schedule_event_exception`, khóa `UNIQUE (event_id, original_start)`.
- Cột `recurrence_ends_at` tính từ `UNTIL` hoặc `COUNT` khi lưu, trống nếu vô hạn, để truy vấn lọc
  chuỗi còn hiệu lực trong khoảng đang xem.
- Sửa "lần này và các lần sau" thực hiện bằng cách kết thúc chuỗi cũ và tạo chuỗi mới.

## Phương án đã cân nhắc

- Tạo sẵn mỗi lần lặp một dòng: không xử lý được chuỗi vô hạn, sửa cả chuỗi phải sửa nhiều dòng.
- Lưu quy tắc và tạo sẵn N tuần tới bằng việc chạy nền: hai nguồn sự thật, phải đồng bộ. Chỉ cần khi
  việc tính khi đọc đo được là chậm.

## Hệ quả

- Thêm thư viện `python-dateutil` khi làm SCH-05.
- Dữ liệu tương thích chuẩn iCalendar, sau này xuất `.ics` hoặc đồng bộ lịch dễ hơn.
- Test phải có trường hợp đổi giờ mùa hè (dùng múi giờ có DST, ví dụ `America/New_York`).
