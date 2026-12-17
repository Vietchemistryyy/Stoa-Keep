# ADR-0005: Lưu tiền bằng số nguyên theo đơn vị nhỏ nhất

- Trạng thái: Đề xuất
- Ngày: 2026-12-17

## Bối cảnh

Module chi tiêu cộng, so sánh và thống kê tiền liên tục. Số thực dấu phẩy động (`float`) không biểu
diễn chính xác được các số như 0,1, nên cộng dồn sẽ lệch. Đa số khoản chi là VND (không có phần thập
phân), nhưng có thể có USD hoặc loại tiền khác (EXP-07).

## Quyết định

- Cột `amount_minor bigint not null check (amount_minor > 0)` lưu số tiền theo đơn vị nhỏ nhất của loại
  tiền, kèm `currency char(3)` theo ISO 4217. 50.000 VND lưu `50000`; 12,34 USD lưu `1234`.
- Số chữ số thập phân của từng loại tiền lấy theo ISO 4217 (VND 0, USD 2, JPY 0).
- Trong code, một value object `Money(amount_minor, currency)` ở `core/` dùng chung. Cộng hai `Money`
  khác loại tiền báo lỗi. Không bao giờ dùng `float` cho tiền, kể cả khi hiển thị trung gian.
- Chưa quy đổi tỷ giá (EXP-08 là Won't). Thống kê tách theo từng loại tiền.

## Phương án đã cân nhắc

- `numeric(14, 2)` + `Decimal`: chính xác nhưng ép mọi loại tiền về 2 chữ số thập phân, VND không có
  phần lẻ nên vô nghĩa, còn loại tiền 3 chữ số (BHD) thì thiếu.
- `float`: loại ngay vì sai số làm tròn.

## Hệ quả

- Nhập và hiển thị phải đổi đơn vị theo loại tiền; gom vào `Money` để không lặp code.
- `bigint` chứa được tới khoảng 9,2 x 10^18 đơn vị nhỏ nhất, dư cho mọi khoản chi cá nhân.
