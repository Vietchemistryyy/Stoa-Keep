# ADR-0006: Ba loại thời gian và ngày logic

- Trạng thái: Đề xuất
- Ngày: 2026-12-17
- Mở rộng: issue #16

## Bối cảnh

Server chạy giờ UTC, người dùng ở Việt Nam (UTC+7). App có ba loại thời gian khác bản chất: thời điểm
tuyệt đối, ngày theo lịch, và quy tắc lặp theo giờ địa phương. Ngoài ra người dùng hay viết tổng kết
sau nửa đêm, khi theo lịch đã sang ngày mới, nhưng trong đầu họ vẫn là "tối nay".

## Quyết định

- Thời điểm tuyệt đối (tạo bản ghi, đăng nhập, giờ bắt đầu sự kiện có giờ) lưu `timestamptz`, luôn ở
  UTC; chỉ đổi sang giờ địa phương khi hiển thị.
- Ngày theo lịch (ngày tiêu tiền, ngày của bài suy ngẫm, sự kiện cả ngày) lưu `date`, không lưu nửa đêm UTC.
- Quy tắc lặp lưu kèm tên múi giờ IANA (ví dụ `Asia/Ho_Chi_Minh`), không lưu độ lệch `+07:00`.
- **Ngày logic**: `logical_date = (giờ địa phương hiện tại - day_start_hour giờ).date()`, mặc định
  `day_start_hour = 4`. Đây là "hôm nay" mặc định khi ghi khoản chi, mở bài suy ngẫm, và mở trang tổng kết.
- Múi giờ và giờ cắt ngày là cột của bảng `user`. Trong lúc chưa có bảng `user`, đọc từ
  `STOA_TIMEZONE` và `STOA_DAY_START_HOUR` như #16 đã ghi.
- Một nơi duy nhất trong `core/` tính "bây giờ" và "hôm nay"; cấm `date.today()` và `datetime.now()`
  không có múi giờ (ruff `DTZ`). Hàm nhận đồng hồ làm tham số để test được mọi thời điểm.

## Phương án đã cân nhắc

- Ngày bắt đầu lúc 0h: đúng lịch nhưng tổng kết lúc 0h30 rơi sang ngày mới, sai với cách người dùng nghĩ.
- Lưu mọi thứ bằng `timestamptz`, kể cả ngày theo lịch: gây lỗi lệch một ngày khi xem ở múi giờ khác.

## Hệ quả

- Issue #16 thêm tiêu chí: `logical_today()` và test "0h30 ngày 17 giờ Việt Nam vẫn là ngày 16".
- Người dùng đổi múi giờ thì dữ liệu cũ không đổi: `date` vẫn là ngày đó, `timestamptz` hiển thị theo
  múi giờ mới.
