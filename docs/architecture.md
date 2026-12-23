# Kiến trúc

Stoa Keep là một **modular monolith**: một app FastAPI, một database, chia thành các module
có ranh giới rõ ràng. Đủ đơn giản cho một người vận hành, và khi cần vẫn tách được một module
ra thành service riêng mà không phải viết lại.

## Các lớp

```
src/stoa_keep/
├── core/      Hạ tầng: cấu hình, database, health check
├── web/       Giao diện chung: trang chủ, layout, CSS
├── modules/   Tính năng nghiệp vụ, mỗi tính năng một package
└── ai/        Module AI dùng chung
```

| Lớp | Được import | Không được import |
|---|---|---|
| `core` | thư viện ngoài | `web`, `modules`, `ai` |
| `ai` | `core` | `web`, `modules` |
| `modules/<tên>` | `core`, `ai`, `web.templating` | module nghiệp vụ khác |
| `web` | `core` | `modules`, `ai` |
| `main.py` | tất cả, để gắn router | |

Hai module cần dùng chung một thứ thì đưa thứ đó xuống `core`, không import chéo.

## Cấu trúc một module nghiệp vụ

```
modules/expenses/
├── __init__.py
├── models.py     Bảng database (SQLModel, table=True)
├── schemas.py    Dữ liệu vào/ra (Pydantic), tách khỏi model để không lộ cột nội bộ
├── service.py    Logic nghiệp vụ, nhận Session, không biết gì về HTTP
├── router.py     Route FastAPI, chỉ kiểm tra input và gọi service
└── templates/    Template riêng của module (tùy chọn)
```

Luồng một request: `router` -> `service` -> `models`/database. Test chủ yếu viết cho `service`.

Thêm một module:
1. Tạo package trong `modules/` theo cấu trúc trên.
2. Gắn router trong `stoa_keep/main.py` (`app.include_router(...)`).
3. Thêm test trong `tests/modules/<tên>/`.

## Sửa tại chỗ, không rời trang

Mỗi thao tác là một trang HTML và một form thường, chạy được khi không có JavaScript. `in-place.js` dùng
lại chính các trang đó, máy chủ không cần route hay template riêng:

- `data-opens-in-row`, `data-opens-dialog` trên đường dẫn: lấy phần `data-fragment` của trang đích, mở
  ngay tại dòng hoặc trong hộp thoại.
- `data-in-place` trên form: lưu xong thì ở lại trang, thay các phần `data-live` (phải có `id`) bằng bản
  mới và giữ nguyên vị trí cuộn. Lỗi từng ô do `form-messages.js` hiện.
- `data-undo` trên đường dẫn xóa: xóa ngay rồi hiện nút "Hoàn tác".

Khi thêm HTMX (#18), các thuộc tính này đổi sang `hx-get`, `hx-select`, `hx-swap` mà không phải sửa máy chủ.

## Trang lỗi

`web/error_pages.py` đổi lỗi thành trang HTML khi trình duyệt mở trang (`Accept: text/html`), còn client
API vẫn nhận JSON. Route chỉ cần `raise HTTPException(404)`; muốn nói rõ lý do cho người dùng thì viết
tiếng Việt vào `detail`. Trang lỗi 500 không đọc database và không nêu chi tiết lỗi.

## Module AI

Các module nghiệp vụ không gọi thẳng SDK của nhà cung cấp AI. Chúng dùng interface chung:

```python
from stoa_keep.ai import ChatMessage, get_ai_provider, load_prompt

provider = get_ai_provider()
prompt = load_prompt("evening_reflection", entry_date="16/12/2026", journal_entry=text)
answer = await provider.complete([ChatMessage(role="user", content=prompt)])
```

- `ai/providers/base.py`: interface `AIProvider`. Mỗi nhà cung cấp là một file trong
  `ai/providers/`, chỉ file đó được import SDK của nhà cung cấp.
- `ai/factory.py`: chọn provider theo `STOA_AI_PROVIDER`. Mặc định `disabled`: app vẫn chạy,
  lời gọi AI báo `AIDisabledError`.
- `ai/prompts/*.md`: prompt tách khỏi code, biến dạng `{ten_bien}`.
- Key của nhà cung cấp đọc từ `STOA_AI_API_KEY` (SecretStr), không bao giờ nằm trong code.
- Test dùng provider giả, không gọi mạng.

Thêm nhà cung cấp AI:
1. `uv add <sdk>`.
2. Tạo `ai/providers/<tên>.py` có class với `name` và `async def complete(...)`.
3. Thêm tên vào `ai_provider` trong `core/config.py` và một nhánh `case` trong `ai/factory.py`.
4. Thêm test với SDK được giả lập.
