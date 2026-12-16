# Hướng dẫn cho Claude khi làm việc trong repo này

- Người dùng viết tiếng Việt; trả lời và viết comment/docs bằng tiếng Việt.
- Quản lý Python bằng `uv` (không dùng pip trực tiếp): `uv add <pkg>`, `uv run <cmd>`.
- Trước khi commit: `uv run ruff check . && uv run ruff format . && uv run pytest`.
- Không bao giờ ghi key/mật khẩu vào code. Thêm cấu hình mới vào `config.py` (prefix `STOA_`)
  và `.env.example` với giá trị mẫu. Giá trị bí mật dùng `SecretStr`.
- Mỗi tính năng mới (chi tiêu, lịch trình, suy ngẫm) là một router riêng trong
  `src/stoa_keep/routers/`, model trong `src/stoa_keep/models/`, template trong `templates/`.
- Mỗi tính năng cần có test trong `tests/`.
- Tuân theo quy trình và quy ước đặt tên trong `docs/process.md`: nhánh `<loại>/<mô-tả-ngắn>`
  (không dùng tên ngẫu nhiên), Conventional Commits, tên biến/hàm/bảng tiếng Anh đủ nghĩa.
- Không dùng emoji trong code, commit, PR, issue và tài liệu.
- Quyết định kỹ thuật lớn ghi thành ADR trong `docs/adr/`.
