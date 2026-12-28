# Stoa Keep

> *"Mỗi tối, hãy xem lại ngày của mình."* (Seneca)

**Stoa Keep** là web app cá nhân để cuối ngày ngồi lại với chính mình: ghi lại suy nghĩ, xem mình đã
tiêu gì, đã làm gì và ngày mai sẽ làm gì.

Tên gọi lấy từ **Stoa**, hiên cột ở Athens nơi các triết gia Khắc kỷ (Stoic) giảng dạy, và **Keep**,
vừa là "giữ gìn" vừa là tòa tháp vững chãi nhất trong một lâu đài: nơi bạn trở về khi ngày dài hay
tâm trạng không tốt.

## Tính năng (dự kiến)

| Phần | Mô tả | Trạng thái |
|---|---|---|
| Suy ngẫm | Nhật ký cuối ngày theo câu hỏi kiểu Stoic | Chưa làm |
| Chi tiêu | Ghi và thống kê chi tiêu | Chưa làm |
| Lịch trình | Kế hoạch, việc cần làm, lịch | Chưa làm |

Yêu cầu chi tiết nằm trong [docs/requirements.md](docs/requirements.md), thiết kế hệ thống trong
[docs/system-design.md](docs/system-design.md).

Hiện tại repo mới có **bộ khung**: server chạy được, trang chủ, kiểm tra sức khỏe, test, và các lớp bảo vệ bí mật.

## Công nghệ

| Thành phần | Dùng gì | Vì sao |
|---|---|---|
| Quản lý Python | [uv](https://docs.astral.sh/uv/) | Nhanh, một công cụ lo cả Python, venv và thư viện |
| Web framework | [FastAPI](https://fastapi.tiangolo.com/) | Gọn, dễ đọc, có sẵn trang tài liệu API tại `/docs` |
| Giao diện | Jinja2 (HTML render từ server), [HTMX](https://htmx.org/), [Alpine.js](https://alpinejs.dev/) | Không cần học React/Node; HTMX thay từng phần trang, Alpine.js lo trạng thái nhỏ trên trình duyệt |
| Database | PostgreSQL 17 + [SQLModel](https://sqlmodel.tiangolo.com/) + [Alembic](https://alembic.sqlalchemy.org/) | Chuẩn công nghiệp; migration có version, rollback được |
| Đóng gói | Docker, docker compose | Máy local, CI và server chạy cùng một image |
| Cấu hình | pydantic-settings + `.env` | Tách bí mật ra khỏi code |
| Chất lượng code | ruff (lint + format), mypy (kiểu dữ liệu), pytest | Tiêu chuẩn phổ biến của Python |
| Bảo vệ bí mật | gitleaks, pre-commit, GitHub Actions | Chặn lộ key ở cả máy bạn và trên GitHub |

## Chạy lần đầu

Cần cài [uv](https://docs.astral.sh/uv/getting-started/installation/) và
[Docker](https://docs.docker.com/get-docker/) (Docker Desktop đã có sẵn `docker compose`).

```bash
git clone https://github.com/Vietchemistryyy/Stoa-Keep.git
cd Stoa-Keep
cp .env.example .env         # tạo file cấu hình riêng (không bị commit)
```

Có hai cách chạy:

**Cách 1: chạy toàn bộ bằng Docker** (giống hệt môi trường server)

```bash
docker compose up --build    # build image, chạy Postgres + app, tự chạy migration
```

**Cách 2: database trong Docker, app chạy trực tiếp** (sửa code thấy ngay, dùng khi đang code)

```bash
uv sync                      # cài Python đúng phiên bản + mọi thư viện vào .venv
uv run pre-commit install    # bật kiểm tra tự động trước mỗi commit
docker compose up -d db      # chỉ chạy Postgres
uv run alembic upgrade head  # tạo bảng trong database
uv run stoa-keep create-user # tùy chọn: tạo tài khoản bằng lệnh thay vì ở trang /signup
uv run stoa-keep             # chạy server (STOA_DEBUG=true thì tự tải lại khi sửa code)
```

Mở http://127.0.0.1:8000 để xem trang chủ, http://127.0.0.1:8000/docs để xem API.

## Các lệnh hay dùng

```bash
uv run stoa-keep                  # chạy server
uv run stoa-keep create-user      # tạo tài khoản (mật khẩu hỏi khi chạy, không qua tham số)
uv run stoa-keep grant-admin      # nâng một tài khoản có sẵn thành admin (hỏi email khi chạy)
docker compose exec app stoa-keep grant-admin  # như trên, khi app chạy bằng Docker
uv run pytest                     # chạy test (dùng SQLite tạm, không cần Postgres)
uv run pytest -n auto             # chạy test song song trên mọi nhân CPU, nhanh hơn khi chạy toàn bộ
uv run pytest --cov               # chạy test và đo độ phủ, dưới 80% thì báo lỗi
uv run mypy                       # kiểm tra kiểu dữ liệu trong src/
uv run ruff check .               # tìm lỗi code
uv run ruff format .              # tự định dạng code
uv run pre-commit run --all-files # chạy toàn bộ kiểm tra như lúc commit
uv add <tên-thư-viện>             # thêm thư viện
uv run alembic upgrade head       # áp dụng migration database
docker compose up --build         # chạy app + database bằng Docker
docker compose down               # dừng container, giữ dữ liệu
```

Chạy test với Postgres thật (như CI): đặt
`STOA_TEST_DATABASE_URL=postgresql+psycopg://stoa_keep:stoa_keep@localhost:5432/stoa_keep_test`
sau khi tạo database `stoa_keep_test`. Thêm `-n auto` thì mỗi tiến trình tự tạo database riêng (`stoa_keep_test_gw0`,
`stoa_keep_test_gw1`...), nên user trong địa chỉ trên phải có quyền tạo database.

## Cấu trúc thư mục

```
Stoa-Keep/
├── src/stoa_keep/          # Toàn bộ code của app
│   ├── __init__.py         # Hàm main(): lệnh `uv run stoa-keep` gọi vào đây
│   ├── main.py             # Tạo FastAPI app, gắn router của mọi phần
│   ├── core/               # Hạ tầng dùng chung, không có logic nghiệp vụ
│   │   ├── config.py       #   Đọc cấu hình từ .env (nơi DUY NHẤT đọc bí mật)
│   │   ├── db.py           #   Kết nối database
│   │   └── health.py       #   GET /health
│   ├── web/                # Giao diện chung
│   │   ├── pages.py        #   GET /  (trang chủ)
│   │   ├── templating.py   #   Cấu hình Jinja2
│   │   ├── templates/      #   File HTML
│   │   └── static/         #   CSS, ảnh, JS
│   ├── modules/            # Tính năng nghiệp vụ, mỗi tính năng một thư mục con
│   │                       #   (reflection, expenses, schedule...), xem docs/architecture.md
│   └── ai/                 # Module AI dùng chung cho mọi tính năng
│       ├── types.py        #   ChatMessage, AIError
│       ├── factory.py      #   Chọn nhà cung cấp AI theo STOA_AI_PROVIDER
│       ├── providers/      #   Interface AIProvider và các cài đặt cụ thể
│       └── prompts/        #   Prompt dạng file .md
├── tests/                  # Test tự động (pytest), cùng cấu trúc với src/
├── migrations/             # Migration database (Alembic), xem migrations/README.md
├── docker/entrypoint.sh    # Chạy migration rồi khởi động app trong container
├── Dockerfile              # Đóng gói app thành image, chạy bằng user thường
├── compose.yaml            # Chạy app + PostgreSQL trên máy local
├── render.yaml             # Môi trường staging trên Render, cách dựng ở docs/runbook.md
├── alembic.ini             # Cấu hình Alembic (URL database lấy từ .env)
├── docs/                   # Requirements, system design, kiến trúc, ADR, quy trình làm việc
├── .github/
│   ├── workflows/          # ci.yml kiểm tra mỗi push/PR và deploy staging; các file khác: rollback, sao lưu
│   ├── scripts/            # Script bash mà các workflow dùng
│   └── dependabot.yml      # Tự mở PR khi thư viện có bản vá bảo mật
├── pyproject.toml          # Khai báo project, thư viện, cấu hình ruff/mypy/pytest
├── uv.lock                 # Khóa chính xác phiên bản thư viện (commit file này)
├── .python-version         # Phiên bản Python (3.13)
├── .env.example            # Mẫu cấu hình, được commit
├── .gitignore              # Danh sách file không bao giờ được commit
├── .pre-commit-config.yaml # Kiểm tra chạy trước mỗi commit
├── SECURITY.md             # Quy tắc bảo mật
├── AGENTS.md               # Quy tắc làm việc cho mọi coding agent
└── CLAUDE.md               # Import AGENTS.md để Claude Code đọc cùng bộ quy tắc
```

## App hoạt động thế nào

1. `uv run stoa-keep` gọi `main()` trong `__init__.py`, hàm này khởi động **uvicorn** (web server).
2. Uvicorn nạp `app` trong `main.py`. Bảng database được tạo trước đó bằng `alembic upgrade head`
   (trong Docker, `docker/entrypoint.sh` tự chạy lệnh này trước khi khởi động app).
3. Khi trình duyệt mở `/`, FastAPI tìm router khớp đường dẫn (`web/pages.py`), router render
   `web/templates/index.html` thành HTML và trả về.
4. Mọi cấu hình (cổng, database, secret key) được đọc từ `.env` qua `core/config.py`. Biến môi trường
   đều có tiền tố `STOA_`.

## Quy ước làm việc

- **Nhánh**: `<loại>/<mô-tả-ngắn>`, ví dụ `feat/expense-tracking`, `fix/login-redirect`.
  Không làm trực tiếp trên `main`; mọi thay đổi đi qua pull request.
- **Commit**: theo [Conventional Commits](https://www.conventionalcommits.org/), ví dụ
  `feat: thêm trang ghi chi tiêu`. Loại hay dùng: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`.
- **Đặt tên**: biến, hàm, file, nhánh phải có nghĩa. Không dùng emoji trong code, docs, commit.
- **Chi tiết**: quy trình đầy đủ và bảng quy ước nằm trong [docs/process.md](docs/process.md).

## Giữ bí mật an toàn

Repo này **public**, nên ai cũng đọc được mọi thứ bạn commit. Bốn lớp bảo vệ:

1. **`.gitignore`**: `.env`, file key, database không bao giờ được git theo dõi.
2. **pre-commit trên máy bạn**: gitleaks quét key/token, chặn private key và chặn file `.env` trước khi commit.
3. **CI trên GitHub**: quét lại toàn bộ lịch sử bằng gitleaks ở mỗi push/PR.
4. **`SecretStr`** trong code: giá trị bí mật không bị in ra log.

Nên bật thêm trên GitHub: *Settings → Code security → Secret scanning* và *Push protection*
(miễn phí cho repo public). Chi tiết xem [SECURITY.md](SECURITY.md).
