# ADR-0007: Mọi dữ liệu thuộc về một user, khóa chính bigint

- Trạng thái: Đề xuất
- Ngày: 2026-12-17

## Bối cảnh

Hiện chỉ có một user, nhưng requirements yêu cầu dữ liệu sẵn sàng cho nhiều user. Rò dữ liệu giữa
user (IDOR) là lỗi bảo mật phổ biến. Kiểu khóa chính cũng cần chốt trước bảng nghiệp vụ đầu tiên.

## Quyết định

- Mọi bảng nghiệp vụ có `user_id bigint not null references "user"(id) on delete cascade`, và mọi index
  truy vấn bắt đầu bằng `user_id`.
- Mọi hàm service nhận `user_id` làm tham số bắt buộc. Truy vấn một bản ghi theo `id` luôn kèm
  `user_id`. Không thấy thì trả 404, không trả 403.
- Có test cô lập dữ liệu (NFR-07): hai user, user A gọi mọi route có `id` của user B, tất cả ra 404.
  Test này mở rộng mỗi khi thêm route.
- Khi mở cho user thứ hai: thêm Row-Level Security của Postgres làm lớp phòng thủ thứ hai, bằng một ADR mới.
- Khóa chính `bigint generated always as identity`.

## Phương án đã cân nhắc

- Thêm `user_id` khi có nhiều user: rẻ lúc đầu, nhưng migration dữ liệu thật về sau rủi ro và dễ sót truy vấn.
- Mỗi user một schema hoặc database: cô lập tuyệt đối nhưng quá nặng ở quy mô này.
- UUID v4: phân mảnh index B-tree. UUID v7: tốt nhưng Postgres 17 chưa có hàm sinh sẵn, và chưa có nhu
  cầu sinh id ngoài database. Xét lại khi có app offline hoặc đồng bộ nhiều nguồn.

## Hệ quả

- Tạo user mới phải tạo dữ liệu mặc định của user đó (ví dụ danh mục chi tiêu) trong cùng transaction.
- URL lộ số thứ tự bản ghi; chấp nhận được vì mọi truy cập đã kiểm tra quyền sở hữu.
