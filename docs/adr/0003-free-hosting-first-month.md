# ADR-0003: Host miễn phí trên Render + Neon trong tháng đầu

- Trạng thái: Chấp nhận
- Ngày: 2026-12-16

## Bối cảnh

Trong tháng đầu (sprint 0 đến sprint 2) dự án chưa muốn trả tiền hạ tầng. Phương án trả phí được xét
lại sau sprint 2, dựa trên số đo thật.

Các phương án miễn phí đã so sánh:

| Phương án | Cần thẻ | Giới hạn chính |
|---|---|---|
| Render Free + Neon Free | Không | Ngủ sau 15 phút không truy cập, khoảng 1 phút để thức dậy; 750 giờ chạy/tháng chung cho workspace; Neon 1 GB mỗi project |
| Oracle Cloud Always Free | Có | Hay hết máy (out of host capacity); máy nhàn rỗi 7 ngày có thể bị thu hồi |
| Cloud Run + Neon Free | Có | Khởi động lạnh; cần Artifact Registry và cấu hình IAM |

Nguồn: [Render Free](https://render.com/docs/free),
[Neon Free](https://neon.com/docs/introduction/free-plan),
[Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm),
[Cloud Run pricing](https://cloud.google.com/run/pricing). Đọc ngày 2026-12-16.

## Quyết định

- Ba web service trên Render Free (`develop`, `staging`, `production`) chạy cùng một image từ GHCR.
- Ba project trên Neon Free làm database, mỗi môi trường một project.
- Không dùng Postgres của Render Free: hết hạn sau 30 ngày và mỗi workspace chỉ được một database.
- Backup bằng `pg_dump` hằng ngày qua GitHub Actions.

## Hệ quả

- App ngủ khi không dùng; lần truy cập đầu mất khoảng 1 phút. Chấp nhận được khi đang xây.
- Vì app đóng gói Docker và cấu hình qua biến `STOA_*`, chuyển sang nơi khác chỉ là đổi bước deploy
  và chuyển dữ liệu bằng `pg_dump`.
- Cuối sprint 2: đo thời gian thức dậy, dung lượng database, số giờ đã dùng trên Render, rồi chọn giữa
  giữ nguyên, lên gói trả phí của Render, hoặc chuyển sang một VPS (ví dụ Hetzner khoảng 6 EUR/tháng).
  Quyết định ghi thành ADR mới.
