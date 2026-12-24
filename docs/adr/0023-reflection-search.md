# ADR-0023: Tìm bài suy ngẫm bằng cách so chữ trong Python

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

REF-06 cần tìm toàn văn trong các bài suy ngẫm cũ, gõ không dấu vẫn tìm được. System design dự kiến dùng full-text
search của Postgres với `unaccent`, hoặc `pg_trgm`, và đo rồi mới chọn. Mỗi user có nhiều nhất một bài một ngày, và
chỉ tìm trong bài của chính mình.

## Quyết định

- `modules/reflection/search.py` đọc mọi bài của user rồi so chữ trong Python, dùng lại `without_accents` của
  `core/people.py`. Không thêm extension, cột hay migration.
- Bài khớp khi có đủ mọi chữ cần tìm, tính theo nguyên chữ. Bài có cả cụm liền nhau đứng trước, rồi tới bài mới hơn.
- Chữ gõ không dấu khớp mọi dấu; chữ gõ có dấu chỉ khớp đúng dấu đó. "hòa" và "hoà" là một.
- Hiện tối đa 50 bài, kèm tổng số bài khớp.
- Chữ cần tìm gửi bằng `POST`, vì log của máy chủ ghi cả đường dẫn, mà chữ cần tìm cũng riêng tư như bài viết (NFR-05).

## Số đo

Dữ liệu giả, ngày nào cũng viết 300 chữ. Chỉ tính phần so chữ trên máy phát triển, chưa tính đọc database và chưa
đo trên Render.

| Số năm | Bài nào cũng khớp | Không bài nào khớp |
|---|---|---|
| 1 | 105 ms | 56 ms |
| 5 | 484 ms | 266 ms |
| 10 | 1019 ms | 527 ms |

## Phương án đã cân nhắc

- Full-text search với `unaccent`: nhanh hơn khi có nhiều bài, nhưng cần extension và index riêng, vẫn phải tự viết
  phần phân biệt có dấu và không dấu, và test mặc định chạy SQLite nên không kiểm tra được.
- `pg_trgm`: khớp cả giữa chữ, tìm "an" ra cả "làm", "bạn"; cũng cần extension.

## Hệ quả

- Chạy giống nhau trên SQLite và Postgres.
- Thời gian tăng đều theo số bài. Khi log cho thấy tìm kiếm vượt 300 ms (NFR-01) thì chuyển sang full-text search
  của Postgres; giao diện và kiểu kết quả giữ nguyên được.
