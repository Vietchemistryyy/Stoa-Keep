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

Hiện tại repo mới có **bộ khung**: server chạy được, trang chủ, kiểm tra sức khỏe, test, và các lớp bảo vệ bí mật.

## Công nghệ

| Thành phần | Dùng gì | Vì sao |
|---|---|---|
| Quản lý Python | [uv](https://docs.astral.sh/uv/) | Nhanh, một công cụ lo cả Python, venv và thư viện |
| Web framework | [FastAPI](https://fastapi.tiangolo.com/) | Gọn, dễ đọc, có sẵn trang tài liệu API tại `/docs` |
| Giao diện | Jinja2 (HTML render từ server) | Không cần học React/Node; sau này có thể thêm HTMX |
| Database | SQLite + [SQLModel](https://sqlmodel.tiangolo.com/) | Một file, không cần cài server; đổi sang Postgres khi có nhiều user |
| Cấu hình | pydantic-settings + `.env` | Tách bí mật ra khỏi code |
| Chất lượng code | ruff (lint + format), pytest | Tiêu chuẩn phổ biến của Python |
| Bảo vệ bí mật | gitleaks, pre-commit, GitHub Actions | Chặn lộ key ở cả máy bạn và trên GitHub |

## Chạy lần đầu

Cần cài [uv](https://docs.astral.sh/uv/getting-started/installation/) trước.

```bash
git clone https://github.com/Vietchemistryyy/Stoa-Keep.git
cd Stoa-Keep

uv sync                      # cài Python đúng phiên bản + mọi thư viện vào .venv
cp .env.example .env         # tạo file cấu hình riêng (không bị commit)
uv run pre-commit install    # bật kiểm tra tự động trước mỗi commit

uv run stoa-keep             # chạy server
```

Mở http://127.0.0.1:8000 để xem trang chủ, http://127.0.0.1:8000/docs để xem API.

## Các lệnh hay dùng

```bash
uv run stoa-keep                  # chạy server
uv run pytest                     # chạy test
uv run ruff check .               # tìm lỗi code
uv run ruff format .              # tự định dạng code
uv run pre-commit run --all-files # chạy toàn bộ kiểm tra như lúc commit
uv add <tên-thư-viện>             # thêm thư viện
```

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
├── docs/                   # Kiến trúc, ADR (quyết định kỹ thuật), quy trình làm việc
├── data/                   # File database SQLite (bị gitignore, chỉ nằm trên máy bạn)
├── .github/
│   ├── workflows/ci.yml    # GitHub tự chạy lint + test + quét bí mật mỗi lần push/PR
│   └── dependabot.yml      # Tự mở PR khi thư viện có bản vá bảo mật
├── pyproject.toml          # Khai báo project, thư viện, cấu hình ruff/pytest
├── uv.lock                 # Khóa chính xác phiên bản thư viện (commit file này)
├── .python-version         # Phiên bản Python (3.13)
├── .env.example            # Mẫu cấu hình, được commit
├── .gitignore              # Danh sách file không bao giờ được commit
├── .pre-commit-config.yaml # Kiểm tra chạy trước mỗi commit
├── SECURITY.md             # Quy tắc bảo mật
└── CLAUDE.md               # Hướng dẫn cho Claude khi code tiếp trong repo
```

## App hoạt động thế nào

1. `uv run stoa-keep` gọi `main()` trong `__init__.py`, hàm này khởi động **uvicorn** (web server).
2. Uvicorn nạp `app` trong `main.py`. Lúc khởi động, `init_db()` tạo bảng trong database nếu chưa có.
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
