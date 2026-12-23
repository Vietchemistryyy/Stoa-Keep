# ADR-0009: Trang tổng kết ghép các mục do module tự đăng ký

- Trạng thái: Đề xuất
- Ngày: 2026-12-17

## Bối cảnh

Trang tổng kết cuối ngày (REV-01 đến REV-03) cần dữ liệu của chi tiêu, lịch trình và suy ngẫm. Theo
ADR-0004, module không import lẫn nhau và `web` không import `modules`. Mỗi mục trên trang lỗi thì
không được làm hỏng các mục khác.

## Quyết định

- `core/daily_review.py` định nghĩa `DailyReviewSection` (khóa, tiêu đề, thứ tự, đường dẫn partial, script
  mục đó cần, và hàm tóm tắt cho AI tùy chọn, thêm khi làm REF-07) cùng `register_section()` và `sections()`.
- Mỗi module tự cung cấp mục của mình; `main.py` đăng ký lúc khởi động (nơi duy nhất được import mọi thứ).
- `web/review.py` dựng khung trang từ `sections()`. Mỗi mục là một phần tử HTMX tự tải partial của
  module (`hx-trigger="load"`), nên các mục tải song song và lỗi ở mục nào chỉ hiện ở mục đó.
- Module `reflection` lấy ngữ cảnh cho AI qua `ai_context` của các mục, không biết module nào cung cấp.

## Phương án đã cân nhắc

- Module `review` truy vấn thẳng bảng của module khác: phá quyền sở hữu bảng, đổi schema là vỡ trang.
- Module `review` import service của module khác: phá quy tắc ADR-0004.
- Sự kiện nghiệp vụ (pub/sub) để dựng sẵn bảng tổng hợp: mạnh nhưng phức tạp, chưa cần ở quy mô này.

## Hệ quả

- Thêm module mới chỉ cần đăng ký một mục, không sửa trang tổng kết.
- Trang tạo nhiều request nhỏ thay vì một; ở quy mô một user không đáng kể.
- `tests/test_architecture.py` không cần đổi: quy tắc phụ thuộc giữ nguyên.
