# Hướng dẫn cho coding agent

Quy tắc chung cho mọi coding agent (Claude Code, Codex, Cursor...) làm việc trong repo này.
`CLAUDE.md` chỉ import file này, nên quy tắc chỉ sửa ở đây.

File này nói cách làm việc và cách viết code. Những gì tài liệu khác đã ghi thì đọc ở đó:

| Cần biết | Đọc |
|---|---|
| Các lớp, luật import, cách thêm module hoặc nhà cung cấp AI | `docs/architecture.md` |
| Các bước của một task, Definition of Done, bảng quy ước đặt tên | `docs/process.md` |
| Lý do đằng sau các quyết định kỹ thuật | `docs/adr/` |
| Yêu cầu và thiết kế hệ thống | `docs/requirements.md`, `docs/system-design.md` |
| Cài đặt lần đầu và cách chạy app | `README.md` |
| Cách viết migration | `migrations/README.md` |
| Dựng server, deploy, xử lý sự cố | `docs/runbook.md` |
| Nguồn, phiên bản và giấy phép của các skill | `.claude/skills/README.md` |

## 1. Giao tiếp

- Người dùng viết tiếng Việt. Trả lời, viết comment, docstring và tài liệu bằng tiếng Việt.
- Tên biến, hàm, bảng, cột bằng tiếng Anh.
- Không dùng emoji ở bất kỳ đâu: code, comment, docs, commit, PR, tên nhánh.

## 2. Quy trình khi nhận task

1. Đọc issue được giao và liệt kê tiêu chí hoàn thành. Đọc ADR và tài liệu liên quan trước khi hỏi:
   điều đã được quyết định thì làm theo, không hỏi lại.
2. Chỗ nào mơ hồ mà ảnh hưởng tới kết quả thì hỏi, không tự đoán.
3. Tạo nhánh từ `main`, tên dạng `<loại>/<mô-tả-ngắn>`, ví dụ `feat/expense-tracking`. Không commit
   thẳng vào `main`.
4. Chỉ sửa những gì task cần. Thấy lỗi hoặc code chưa đạt chuẩn ở ngoài phạm vi thì ghi lại và báo
   cho người dùng, không tự refactor.
5. Trước khi báo xong, chạy các lệnh kiểm tra ở mục 3 và đi qua checklist ở mục 9. Test fail thì
   kiểm tra trên `main` (bằng `git worktree`, không dùng `git stash`) để biết lỗi có sẵn hay do thay
   đổi của mình. Báo đúng kết quả, kể cả phần fail.
6. Commit theo Conventional Commits, push nhánh và mở PR vào `main` theo
   `.github/pull_request_template.md`: liên kết issue, ghép từng tiêu chí với bằng chứng (test, lệnh,
   file). Người dùng là người duyệt và merge; agent không tự merge.
7. Khi sửa theo review, nói rõ từng comment đã được xử lý thế nào.

Không dùng `--no-verify` để bỏ qua pre-commit. Không thêm `# noqa` hay `# type: ignore` để né lỗi, hãy
sửa code. Ngoại lệ duy nhất là khi công cụ báo sai, và phải ghi lý do ngay trên dòng đó.

## 3. Lệnh thường dùng

Python 3.13, quản lý bằng `uv`. Không dùng `pip` trực tiếp.

```bash
uv sync                        # cài thư viện, kèm nhóm dev
uv add <tên-thư-viện>          # thêm thư viện

docker compose up -d db        # chỉ chạy Postgres
uv run alembic upgrade head    # áp dụng migration
uv run stoa-keep               # chạy server tại http://127.0.0.1:8000
docker compose up --build      # chạy cả app và database; sửa code thì phải build lại

uv run pytest                                                 # toàn bộ test
uv run pytest tests/modules/expenses                          # test của một module
uv run pytest tests/core/test_money.py::<tên_test>            # một test
```

Bắt buộc chạy trước mỗi commit:

```bash
uv run ruff check . && uv run ruff format . && uv run mypy && uv run pytest
```

CI còn đo độ phủ test (`uv run pytest --cov`) và đỏ khi dưới 80%.

Mặc định test dùng SQLite tạm; CI chạy với PostgreSQL 17. Thay đổi liên quan tới database (migration,
ràng buộc, truy vấn đặc thù) nên chạy thêm với Postgres qua `STOA_TEST_DATABASE_URL`, xem `README.md`.

## 4. Không gán biến cho hằng số và chuỗi cứng

Viết giá trị trực tiếp tại nơi sử dụng. Không tách ra biến hay hằng số chỉ để "cho gọn" hoặc "cho dễ
đổi sau này".

Không làm:

```python
DEFAULT_LIMIT = 20
EXPENSE_NOT_FOUND_MESSAGE = "Không tìm thấy khoản chi"


def list_recent_expenses(session: Session, user_id: int, limit: int = DEFAULT_LIMIT): ...


raise HTTPException(status_code=404, detail=EXPENSE_NOT_FOUND_MESSAGE)
```

Làm:

```python
def list_recent_expenses(session: Session, user_id: int, limit: int = 20): ...


raise HTTPException(status_code=404, detail="Không tìm thấy khoản chi")
```

Cũng không gán biến trung gian chỉ để dùng một lần ngay dòng sau.

Chỉ tách ra khi có lý do thực sự:

- Cùng một giá trị dùng ở nhiều nơi và các nơi đó bắt buộc phải khớp nhau.
- Giá trị là cấu hình, đọc từ `core/config.py`.
- Giá trị không tự giải thích được, và đặt tên là cách rõ nhất để nói nó là gì.

Không chắc có nên tách hay không thì không tách. Quy tắc áp dụng cho code mới và đoạn code đang sửa;
không refactor các hằng số có sẵn nằm ngoài phạm vi task.

## 5. Cách viết code

- Ưu tiên code dễ đọc, dễ bảo trì hơn code ngắn hay "thông minh". Không viết tính năng chưa được yêu cầu.
- Đọc code xung quanh trước khi viết và theo cấu trúc sẵn có.
- Tên phải nói được mục đích, không viết tắt và không dùng chuỗi số hay mã ngẫu nhiên. Biến, hàm, file:
  `snake_case`. Class: `PascalCase`. Hằng số: `UPPER_SNAKE_CASE`.
- Tên bắt đầu bằng `_` là nội bộ; không truy cập từ module hoặc class khác.
- Mỗi hàm làm một việc. Dài quá khoảng 30 dòng hoặc lồng quá 3 cấp thì cân nhắc tách.
- Khai báo type hint cho tham số và giá trị trả về trong `src/`. Dữ liệu có cấu trúc dùng `dataclass`
  hoặc Pydantic, không truyền `dict` tự do.
- Docstring ngắn, giải thích mục đích, quy tắc nghiệp vụ hoặc lý do. Không lặp lại điều tên hàm và type
  hint đã nói.
- Truyền dependency qua tham số (ví dụ `Session`, `now`), không khởi tạo cứng bên trong hàm, để test
  thay được.
- Thành phần có thể thay thế thì phụ thuộc vào interface, như `AIProvider`. Chưa có nhu cầu thay thế thì
  không tạo interface trước.
- Ưu tiên hàm và composition hơn kế thừa. Chỉ dùng design pattern khi nó giải quyết vấn đề đang có.

## 6. Quy tắc riêng của Stoa Keep

- Hạ tầng ở `core/`, giao diện chung ở `web/`, mỗi tính năng là một package trong `modules/<tên>/`.
  Module không import lẫn nhau. `service.py` không biết gì về HTTP. `tests/test_architecture.py` kiểm
  tra luật import.
- Mọi hàm service đọc hoặc ghi dữ liệu của người dùng phải nhận user sở hữu (`user_id` hoặc `User`), và
  truy vấn theo `id` luôn kèm `user_id`. Bản ghi của người khác trả 404, không trả 403 (ADR-0007).
- Tiền dùng `Money` trong `core/money.py`, không bao giờ dùng `float` (ADR-0005).
- "Bây giờ" và "hôm nay" lấy từ `core/clock.py` hoặc `logical_today_for` trong `core/users.py`, không
  gọi thẳng `datetime.now()` hay `date.today()` (ADR-0006).
- Mọi lời gọi AI đi qua `get_ai_provider()` trong `stoa_keep.ai`, không gọi SDK trong module. Prompt để
  trong `ai/prompts/*.md`, không viết prompt dài trong code (ADR-0004).
- Đổi bảng thì phải có migration viết được cả `upgrade` và `downgrade`.
- Quyết định kỹ thuật lớn ghi thành ADR mới trong `docs/adr/`.

## 7. Xử lý lỗi, bảo mật và cấu hình

- Không dùng `except:` hoặc `except Exception: pass`. Bắt exception cụ thể và xử lý có chủ đích.
- Lỗi nghiệp vụ là exception riêng của module, kế thừa một lớp gốc như `ExpenseError`. Router đổi nó
  thành mã HTTP.
- Kiểm tra dữ liệu ở biên hệ thống: form, API, file, phản hồi của AI và dịch vụ ngoài.
- Cần ghi log thì dùng `logging`; `print` chỉ dành cho lệnh dòng lệnh trong `cli.py`. Không log mật khẩu,
  token, nội dung nhật ký hay dữ liệu cá nhân.
- Không ghi key hay mật khẩu vào code. Cấu hình mới thêm vào `core/config.py` (tiền tố `STOA_`) và
  `.env.example` với giá trị mẫu. Giá trị bí mật dùng `SecretStr`.
- Không commit file `.env`. Repo này public: mọi thứ trong code, commit, issue và PR đều có người đọc được.

## 8. Test

- Mỗi tính năng và mỗi lỗi được sửa đều cần test trong `tests/`, cùng cấu trúc thư mục với
  `src/stoa_keep/`. Test chủ yếu viết cho `service`.
- Tên test nói rõ hành vi và điều kiện, ví dụ `test_cannot_use_archived_category_for_new_expense`.
- Test không gọi mạng. Dùng provider AI giả và truyền `now` thay vì chờ đồng hồ thật. Muốn thử với API
  thật có tính phí thì hỏi người dùng trước, nói rõ mục đích và số lượt gọi.
- Route mới có tham số id loại mới thì khai báo trong `ID_PROVIDERS` của `tests/test_data_isolation.py`.
- Không xóa, bỏ qua hoặc nới lỏng test để có kết quả xanh.

## 9. Checklist trước khi báo xong

- [ ] Đạt từng tiêu chí trong issue, không có thay đổi ngoài phạm vi
- [ ] Tên có nghĩa, có type hint, không tách hằng số không cần thiết (mục 4)
- [ ] Đúng luật import; truy vấn dữ liệu người dùng luôn kèm user sở hữu
- [ ] Lỗi được xử lý cụ thể; không có bí mật hay dữ liệu cá nhân trong code và log
- [ ] Có test cho thay đổi; ruff, mypy và pytest đều pass
- [ ] Tài liệu, `.env.example` và migration được cập nhật nếu liên quan
- [ ] Tóm tắt cho người dùng: đã đổi gì, vì sao, còn tồn đọng gì

## 10. Skill có sẵn

Skill nằm ở `.claude/skills/`. File này luôn được ưu tiên hơn skill. Những chỗ skill nói khác thì làm như sau:

- Trả lời, báo cáo review và tài liệu viết bằng tiếng Việt, không emoji, kể cả khi mẫu của skill bằng tiếng Anh.
- Issue đã có tiêu chí rõ và kế hoạch đã duyệt thì coi là thiết kế đã duyệt, `brainstorming` không hỏi lại.
- Thiết kế và kế hoạch ghi vào issue theo `docs/process.md`, không commit vào `docs/superpowers/`. Skill cần
  file kế hoạch để chạy thì đặt trong `.superpowers/` (đã được git bỏ qua).
- `finishing-a-development-branch`: luôn chọn push và mở PR, không merge vào `main` ở máy.
- `architecture`: viết ADR theo mẫu và cách đánh số đang dùng trong `docs/adr/`.
- `frontend-design`: giữ phong cách và CSS hiện có trong `web/`, chỉ đổi hướng thiết kế khi được yêu cầu. Font
  phải hiển thị đủ dấu tiếng Việt.
- `ponytail`: viết ít code nhất có thể, nhưng vẫn đủ test, type hint và docstring theo mục 5 và 8.
