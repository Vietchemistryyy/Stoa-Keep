# ADR-0002: Ba môi trường, CI/CD và rollback

- Trạng thái: Chấp nhận; phần môi trường và cách deploy được thay thế bởi [ADR-0013](0013-staging-auto-deploy.md)
- Ngày: 2026-12-16

## Bối cảnh

Quy trình phải giống dự án thật: PR vào `main` sau mỗi task, mỗi sprint có một bản dùng được,
và bản production là ứng dụng hoàn chỉnh chạy với dữ liệu thật.

## Quyết định

Ba môi trường dùng chung một Docker image. Image đã chạy ổn ở môi trường trước được đưa nguyên sang
môi trường sau, không build lại.

| Môi trường | Khi nào cập nhật | Image | Dữ liệu | Ai duyệt |
|---|---|---|---|---|
| `develop` | Tự động sau mỗi PR merge vào `main` | `sha-<commit>` | Dữ liệu giả, seed lại tùy ý | Tự động khi CI xanh |
| `staging` | Cuối mỗi sprint, tag `vX.Y.0-rc.N` | Image đã chạy trên `develop` | Dữ liệu dùng thử, giữ qua các sprint | Chủ dự án approve |
| `production` | Khi bản staging đã dùng ổn, tag `vX.Y.0` | Đúng image của bản rc đó | Dữ liệu thật, backup hằng ngày và trước mỗi lần deploy | Chủ dự án approve |

Mô hình nhánh: trunk-based. PR luôn mở vào `main`, không có nhánh `develop` riêng. Việc chuyển bản
giữa các môi trường làm bằng tag.

Pipeline GitHub Actions:

1. Mỗi PR: lint, format, test với Postgres, gitleaks, build thử image, chạy migration lên rồi xuống.
2. Merge vào `main`: build và đẩy image lên GHCR, deploy `develop`, chạy migration, kiểm tra `/health`.
3. Tag `vX.Y.0-rc.N`: deploy `staging` qua GitHub Environment có bước approve.
4. Tag `vX.Y.0`: release-please sinh CHANGELOG; deploy `production` qua GitHub Environment có bước
   approve, chạy `pg_dump` ngay trước migration.
5. Hotfix: nhánh `fix/<mô-tả>` từ `main`, PR như thường, tag `vX.Y.Z+1`.

## Rollback

| Sự cố | Cách xử lý |
|---|---|
| Lỗi trong code app | Workflow "Rollback" deploy lại image của tag trước, không build |
| Migration lỗi | `alembic downgrade`; migration viết theo kiểu expand/contract để image cũ chạy được với schema mới |
| Dữ liệu hỏng | Khôi phục bản `pg_dump` trước lần deploy, hoặc bản backup hằng ngày; test restore mỗi sprint |
| Tính năng mới chưa ổn | Tắt bằng biến `STOA_FEATURE_*` rồi khởi động lại app |

## Hệ quả

- `STOA_ENV` nhận bốn giá trị: `development` (máy local), `develop`, `staging`, `production`.
  Mỗi môi trường có database riêng.
- Mọi migration phải viết được chiều `downgrade`.
