# Hướng dẫn cho Claude khi làm việc trong repo này

- Người dùng viết tiếng Việt; trả lời và viết comment/docs bằng tiếng Việt.
- Quản lý Python bằng `uv` (không dùng pip trực tiếp): `uv add <pkg>`, `uv run <cmd>`.
- Trước khi commit: `uv run ruff check . && uv run ruff format . && uv run pytest`.
- Không bao giờ ghi key/mật khẩu vào code. Thêm cấu hình mới vào `core/config.py` (prefix `STOA_`)
  và `.env.example` với giá trị mẫu. Giá trị bí mật dùng `SecretStr`.
- Tổ chức code theo `docs/architecture.md`: hạ tầng ở `core/`, giao diện chung ở `web/`,
  mỗi tính năng (reflection, expenses, schedule...) là một package trong `modules/<tên>/`
  gồm `models.py`, `schemas.py`, `service.py`, `router.py`. Module không import lẫn nhau.
- Mọi lời gọi AI đi qua `stoa_keep.ai` (`get_ai_provider()`), không gọi thẳng SDK trong module.
  Prompt để trong `ai/prompts/*.md`, không viết prompt dài trong code.
- Mỗi tính năng cần có test trong `tests/`, cùng cấu trúc thư mục với `src/stoa_keep/`.

## Quy ước đặt tên và viết

- Không dùng emoji ở bất kỳ đâu: code, comment, docs, commit, PR, tên nhánh.
- Tên biến, hàm, file, nhánh phải có nghĩa, đọc là hiểu. Không dùng chuỗi số hay mã ngẫu nhiên.
- Tên nhánh: `<loại>/<mô-tả-ngắn>`, chữ thường, nối bằng gạch ngang.
  Ví dụ: `feat/expense-tracking`, `fix/login-redirect`, `docs/setup-guide`, `chore/update-deps`.
- Commit theo Conventional Commits: `<loại>: <mô tả>`, ví dụ `feat: thêm trang ghi chi tiêu`.
  Loại: `feat` (tính năng), `fix` (sửa lỗi), `docs` (tài liệu), `refactor` (sửa cấu trúc),
  `test` (test), `chore` (cấu hình, thư viện, CI).
- Tiêu đề PR dùng cùng định dạng với commit.
- Quy trình đầy đủ (các bước của một task, Definition of Done, sprint) và bảng quy ước đặt tên
  nằm trong `docs/process.md`. Quyết định kỹ thuật lớn ghi thành ADR trong `docs/adr/`.
