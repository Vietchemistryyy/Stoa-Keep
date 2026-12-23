# ADR-0013: Merge vào main tự lên staging, production tách riêng

- Trạng thái: Đề xuất
- Ngày: 2026-12-23
- Thay thế: phần môi trường và cách deploy của [ADR-0002](0002-environments-and-deployment.md)

## Bối cảnh

ADR-0002 định ra ba môi trường trên server: merge lên `develop`, tag rc lên `staging`, bản phát hành lên
`production`. Thực tế mới dựng một app, `stoa-keep-trial`, và chủ dự án muốn dùng nó làm `staging`: merge xong là
thấy ngay bản mới. Một người vừa viết vừa duyệt thì `develop` và `staging` làm cùng một việc.

## Quyết định

- Mỗi lần merge vào `main` và CI xanh, image `sha-<commit>` tự lên `staging`, không cần approve.
- Bỏ môi trường `develop` trên server và tag rc.
- Không workflow nào deploy `production`. Khi dựng `production` thì viết ADR mới cho cách đưa bản lên đó.
- Chỉ deploy khi repo có biến `STAGING_URL`. Biến này vừa là công tắc, vừa là địa chỉ để kiểm tra `/health`, vì
  tên app trên Render không trùng tên môi trường.

## Hệ quả

- `staging` luôn là bản mới nhất của `main`, nên có lúc hỏng. Lùi lại bằng workflow Rollback.
- Database `staging` không được sao lưu, chỉ có lịch sử 6 giờ của Neon Free. Không coi đó là nơi giữ dữ liệu thật
  lâu dài.
- Job release-please bị gỡ vì nó gắn với `production`. Cấu hình release-please và workflow Backup vẫn giữ, chưa chạy.
- `STOA_ENV` vẫn nhận giá trị `develop` để không phải đổi code; không server nào dùng.
