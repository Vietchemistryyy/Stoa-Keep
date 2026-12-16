# ADR-0001: Stack công nghệ

- Trạng thái: Chấp nhận
- Ngày: 2026-12-16

## Bối cảnh

Stoa Keep là dự án cá nhân, một người làm, không có ai hỗ trợ vận hành và gần như không có ngân sách.
Dù vậy, mọi công nghệ phải là chuẩn công nghiệp, scale được khi mở cho nhiều user, và một người
tự vận hành được mà không cần trực.

## Quyết định

| Lớp | Chọn | Lý do |
|---|---|---|
| Ngôn ngữ, công cụ | Python 3.13, uv, ruff, pytest | Đã có trong base, CI nhanh |
| Backend | FastAPI | Một service duy nhất, tự sinh tài liệu OpenAPI |
| Giao diện | Jinja2 + HTMX + Alpine.js | Không có bước build JS, không phải duy trì codebase frontend thứ hai |
| Database | PostgreSQL 17 | Chuẩn công nghiệp; JSONB, full-text search, row-level security khi có nhiều user |
| ORM, migration | SQLModel + Alembic | Migration có version, rollback được |
| Đăng nhập | Session cookie + Argon2 (`argon2-cffi`), một user | Không phụ thuộc dịch vụ ngoài; bảng `user` sẵn cho nhiều user |
| Việc chạy nền | APScheduler trong app | Không cần Redis hay worker riêng |
| Đóng gói | Docker (multi-stage) | Một image chạy ở mọi môi trường |
| CI/CD, registry | GitHub Actions + GitHub Container Registry | Miễn phí cho repo public, không thêm công cụ |
| Quan sát | Log JSON, Sentry gói miễn phí, dịch vụ ping uptime miễn phí | Không tự host công cụ giám sát |
| Backup | `pg_dump` hằng ngày lên object storage | Dữ liệu cá nhân phải khôi phục được |

## Cố ý không làm

Kubernetes, Terraform, microservice, Redis/Celery, SPA React riêng, môi trường preview cho từng PR,
Grafana/Prometheus tự host, nhiều vùng. Chỉ thêm khi có lý do thật, bằng một ADR mới.

## Hệ quả

- SQLite trong base được thay bằng PostgreSQL; `init_db()` (`create_all`) được thay bằng Alembic.
- Test chạy với Postgres thật trong CI (service container).
- Nếu sau này cần app mobile, FastAPI đã có sẵn API; khi đó mới cân nhắc frontend riêng.
