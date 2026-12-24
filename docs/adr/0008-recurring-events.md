# ADR-0008: Sự kiện lặp lưu bằng quy tắc RRULE, tính khi đọc

- Trạng thái: Chấp nhận (cập nhật ngày 2026-12-24 khi làm SCH-05, xem mục "Điều chỉnh khi làm")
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

## Điều chỉnh khi làm

Phần "Quyết định" ở trên giữ nguyên như lúc đề xuất. Khi viết code (#108) đổi các điểm sau:

- Ngoại lệ nhận diện bằng `original_date` (kiểu `date`, theo giờ địa phương của sự kiện) thay cho
  `original_start`. Sự kiện cả ngày không có thời điểm bắt đầu, và chuỗi có nhiều nhất một lần mỗi ngày.
  Nhờ vậy đổi giờ của cả chuỗi không làm mất các lần đã sửa hay bỏ riêng.
- `recurrence_ends_at` thành `recurrence_ends_on` (kiểu `date`), cùng lý do.
- Ngoại lệ có thêm `title`, `start_date`, `end_date`, để một lần đổi được cả tên và chuyển thành cả ngày.
- `rrule` chỉ sinh ra ngày; giờ địa phương ghép vào sau rồi mới đổi sang UTC. `UNTIL` ghi dạng ngày.
  Xuất `.ics` cho sự kiện có giờ thì phải đổi `UNTIL` sang UTC theo RFC 5545.
- Lặp hằng tháng vào ngày 29, 30, 31 thì tháng ngắn rơi vào ngày cuối tháng (`BYMONTHDAY=28,...;BYSETPOS=-1`)
  thay vì bỏ qua tháng đó.
- Sửa cả chuỗi mà quy tắc mới không còn sinh ra ngày của một ngoại lệ thì ngoại lệ đó bị xóa.
- Chưa làm "lần này và các lần sau"; tạm thời đặt ngày kết thúc cho chuỗi cũ rồi ghi chuỗi mới.
