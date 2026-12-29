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

## Bảo mật web

`core/web_security.py` bảo vệ mọi trang, module không phải tự làm gì, trừ một việc: mỗi
`<form method="post">` phải có ô token CSRF, đặt ở cuối form.

```html
<input type="hidden" name="csrf_token" value="{{ csrf_token }}">
```

- JavaScript gửi token qua header `X-CSRF-Token`, lấy từ `<meta name="csrf-token">`. Thiếu hoặc sai token
  thì trả 403. `tests/core/test_web_security.py` đỏ nếu có form nào quên ô này.
- Content-Security-Policy chỉ cho chạy script và nạp CSS từ file của app: không viết `<script>` có nội
  dung, `<style>` hay `onclick="..."` trong template. Thuộc tính `style="--ten-bien: ..."` thì được.
- Trang đăng nhập đếm số lần thử mật khẩu theo IP và theo email trong database
  (`core/login_attempts.py`, ADR-0014). Đổi `STOA_SECRET_KEY` thì các bộ đếm và cookie nhận ra thiết bị quen
  đều hết tác dụng.
- Thư cho người dùng gửi bằng `send_email` trong `core/email.py`, nội dung nằm ở `web/templates/emails/`
  (ADR-0019). Không đưa chi tiêu hay nhật ký vào thư, và chỉ gửi thư định kỳ tới tài khoản có
  `email_verified_at`.
- Đăng nhập bằng Google nằm ở `core/google_sign_in.py` và `web/google_login.py` (ADR-0033). Tài khoản tạo bằng
  Google chưa có mật khẩu: kiểm tra `user.has_password` trước khi hỏi mật khẩu.
- Mỗi request chỉ được gửi lên tối đa 10 MB, vượt quá thì trả 413. File người dùng gửi phải được kiểm tra
  theo nội dung bằng `open_picture` trong `core/pictures.py` và mã hóa lại trước khi lưu (ADR-0012). Riêng GIF
  giữ file gốc sau khi kiểm tra (ADR-0017).
- Ngoài `development`: bắt buộc đặt `STOA_ALLOWED_HOSTS`, `STOA_SECRET_KEY` và `STOA_DATABASE_URL`, log ra
  dạng JSON (`core/json_logging.py`), HTTP bị chuyển sang HTTPS, và app chỉ tin
  `X-Forwarded-*` từ IP trong `STOA_FORWARDED_ALLOW_IPS`. `/health` không bị chuyển hướng hay kiểm tra
  host, vì nơi host gọi thẳng vào container. `/docs` và `/openapi.json` chỉ có ở `development`.
- Chữ và ảnh trong chat được mã hóa trước khi lưu bằng kiểu cột `EncryptedText`, `EncryptedBytes` trong
  `core/encryption.py` (ADR-0031). Bài suy ngẫm, ghi chú và tên danh mục chi tiêu, việc cần làm và tên sự kiện cũng vậy
  (ADR-0050); cột riêng tư mới thì dùng `EncryptedText` hoặc `EncryptedInteger` ngay từ đầu. Không tìm hay so sánh các cột đó bằng SQL được.
- Tài khoản nhận tiền (`core/bank_accounts.py`) cũng mã hóa như vậy. Hiện cho người khác thì phải kiểm tra người đó đang
  nợ tiền, như `groups/transfers.py` (ADR-0049).
- Lỗi database trong log không kèm giá trị của câu lệnh hay dòng dữ liệu (`core/db.py`). Tự ghi log thì cũng
  không đưa nội dung người dùng viết vào.

## Sửa tại chỗ, không rời trang

Mỗi thao tác là một trang HTML và một form thường, chạy được khi không có JavaScript. `in-place.js` dùng
lại chính các trang đó, máy chủ không cần route hay template riêng:

- `data-opens-in-row`, `data-opens-dialog` trên đường dẫn: lấy phần `data-fragment` của trang đích, mở
  ngay tại dòng hoặc trong hộp thoại.
- `data-in-place` trên form: lưu xong thì ở lại trang, thay các phần `data-live` (phải có `id`) bằng bản
  mới và giữ nguyên vị trí cuộn. Lỗi từng ô do `form-messages.js` hiện.
- `data-undo` trên đường dẫn xóa: xóa ngay rồi hiện nút "Hoàn tác".
- `<details class="delete-task">` hỏi lại trước khi xóa: `delete-confirm.js` thêm nút "Thôi" và đóng khi bấm Esc
  hoặc bấm ra ngoài.

Trang chi tiêu, danh mục và quản trị tiếp tục dùng cách này. Tính năng mới dùng HTMX theo mục dưới.

## Báo kết quả sau mỗi thao tác

Người dùng bấm gì cũng phải biết đã xong hay chưa. `notice.js` lo phần này cho mọi trang, trong khung
`data-notice` và `data-connection-notice` của `base.html`:

| Tình huống | Cách làm |
|---|---|
| Đã xong | `data-saved-message="Đã lưu."` trên form. Form thường cần thêm `data-inline-messages`, form gửi bằng HTMX thì không. Chuyển sang trang khác thì câu báo hiện ở trang đó. |
| Xong mới tới trang này, không thì tới trang khác | Thêm `data-saved-path="/trang-khi-xong"` để không báo nhầm |
| Một ô chưa hợp lệ | Câu ngay dưới ô, bằng `field_message` trong `_field_message.html` |
| Máy chủ lỗi hoặc chậm, mất mạng, hết phiên, mục đã bị xóa, đủ `maxlength` | Tự báo. Câu chữ ở `explainProblem` |
| Hoàn tác được | `showNotice("Đã xóa.", { undo })`, bấm Ctrl+Z cũng được |
| Báo từ script khác | `showNotice("...")`, chưa làm được thì thêm `{ isProblem: true }`; sắp chuyển trang thì `keepNotice("...")` |

Câu báo xong tự ẩn sau 5 giây, có nút hoàn tác thì 10 giây. Câu báo lỗi ở lại tới khi người dùng đóng.
Khi cuộc trò chuyện chiếm chỗ chính trên màn hình (trang Chat, cửa sổ chat riêng, khung chat trên điện thoại), hai khung
đó nhường cho dải ngay dưới tên cuộc trò chuyện trong `groups/_chat_notices.html`, để không che tin và ô viết. Người gọi
`showNotice` không phải làm gì khác.
`tests/web/test_action_notices.py` đỏ khi có form gửi `POST` mà chưa khai báo câu báo.

## HTMX và Alpine.js

`base.html` nạp cả hai từ `web/static/vendor/` (phiên bản và cách cập nhật ở `README.md` trong đó).

| Cần gì | Dùng |
|---|---|
| Nội dung mới từ máy chủ: tải một mục, lưu form, tự lưu nháp | HTMX: `hx-get`, `hx-post`, `hx-trigger`, `hx-target` |
| Trạng thái chỉ có trên trình duyệt: mở/đóng, đếm chữ, giữ nháp trong `localStorage` | Alpine: `x-data`, `x-show`, `x-on` |
| Chỉ đổi cách hiển thị, CSS làm được | CSS, `<details>`, `<dialog>` |

Quy ước template partial:

- Tên file bắt đầu bằng `_`, ví dụ `_plan_tomorrow.html`, và ghi các biến cần có ở comment đầu file. Trang
  đầy đủ `include` chính file đó, nên lần mở đầu và lần HTMX tải lại luôn giống nhau.
- Route trả partial nằm dưới `/partials/`, trong module là
  `/<module>/partials/<tên>`, chỉ trả mảnh HTML đó và kiểm tra quyền như mọi route khác.
- Phần tử có `hx-get` vẫn có `href` hoặc nằm trong form thường khi thao tác đó cần chạy được lúc không có
  JavaScript. Đặt `id` cho nút được thay để con trỏ bàn phím không bị mất sau khi thay.
- `htmx-setup.js` tự gửi token CSRF theo mọi request, và đưa cả trang về `/login` khi hết phiên đăng nhập.
- Mã lỗi thì HTMX không thay nội dung và trang hiện thông báo chung, trừ 400 (form có ô chưa hợp lệ, trả lại
  form kèm thông báo) và 409 (hai bản lệch nhau, trả kèm mảnh HTML để chọn).
- Cả một vùng gồm nhiều form, như danh sách việc cần làm: đặt `hx-boost="true"` cùng `hx-target`, `hx-select`
  trên vùng đó. Form và đường dẫn bên trong viết như HTML thường, HTMX gửi chúng rồi chỉ thay vùng này, nên
  không cần route `/partials/`.

Alpine là bản dành cho Content-Security-Policy: khai báo component bằng `Alpine.data(...)` trong một file ở
`web/static/`, lắng nghe sự kiện `alpine:init`, và nạp file trong `{% block head %}`. HTMX đã tắt
`allowEval`, nên không dùng `hx-on` hay bộ lọc trong `hx-trigger`.

## Mục trên trang tổng kết cuối ngày

Module muốn góp một mục vào `/review` thì khai báo một `DailyReviewSection` (`core/daily_review.py`), thêm
route partial của mục đó, rồi đăng ký trong `register_module_hooks()` ở `main.py`. Không sửa trang tổng kết.
`is_in_scene` đặt mục vào cảnh đầu trang (hiên đèn của việc trong ngày) thay vì một ô bên dưới.
Mỗi mục tự tải bằng HTMX nên lỗi ở mục nào chỉ hiện ở mục đó (ADR-0009).

## Dữ liệu trong file xuất

Bảng mới có dữ liệu của người dùng thì khai báo một `ExportTable` (`core/data_export.py`) trong `export.py` của
module, rồi đăng ký trong `register_module_hooks()` ở `main.py`. Hàm `rows` chỉ trả dữ liệu của user nhận vào và
đọc từng đợt (`yield_per`), không gom hết vào danh sách. Bảng không cần xuất thì ghi lý do trong
`tests/core/test_data_export.py`; quên cả hai thì test đỏ (ADR-0024).

## Thông báo trên chuông

Module muốn báo điều gì mới thì viết một hàm nhận `(session, user)` và trả danh sách `Notification`
(`core/notifications.py`), rồi đăng ký trong `register_module_hooks()` ở `main.py`. Không sửa chuông ở đầu
trang. Hàm chạy mỗi lần mở trang và mỗi lần trình duyệt hỏi lại nên chỉ được đọc rất ít dòng, và phải tự
kiểm tra người nhận (ví dụ `user.is_admin`). Thông báo hết khi dữ liệu gốc đổi, không có nút "đã đọc"
(ADR-0020).

Script của trang vừa làm số thay đổi thì phát `notifications-stale` trên `document` để chuông hỏi lại ngay;
muốn biết khi nào có số mới thì nghe `notifications-updated`. Trang tự hỏi lại khi máy chủ vừa có lần ghi database nào
đó, kể cả khi thẻ bị ẩn (ADR-0035), nên module không phải báo gì thêm.

Việc đáng báo cả khi người nhận không mở trang thì gửi thêm Web Push (ADR-0027): route gọi
`background.add_task(send_push, user_ids, PushMessage(...))` sau khi lưu xong. `key` phải trùng `key` của
`Notification` trên chuông, vì thông báo tự đóng khi mục đó không còn trên chuông. Việc không có trên chuông thì đặt
`is_on_bell=False`, thông báo đóng khi người dùng mở `path`. Nội dung riêng tư thì kèm `discreet_body`. Tạm im và ẩn nội
dung do `send_push` lo; module chỉ chọn người nhận, bỏ người vừa làm việc đó ra.

Người đang nhìn vào app thì thấy tin mới bằng thẻ nhỏ trong trang, do `message-alerts.js` hiện khi số tin trên chuông tăng
và cuộc trò chuyện đó chưa mở. Câu chữ và người nhận lấy từ `groups/pushes.py`, nên tạm im, tắt chuông và ẩn nội dung có
hiệu lực như thông báo ngoài trang.

## Khung chat nhỏ

`_app_layout.html` đặt khung chat ở góc dưới mọi trang (`_chat_window.html`, `chat-window.js`). `web/` không biết
gì về module nhóm: khung chỉ tải mảnh HTML từ `/groups/partials/window` và `/groups/{id}/partials/window`. Trang
của nhóm dùng chung `_conversation.html` với khung nhỏ và bỏ trống `{% block chat_window %}`, nên mỗi trang
chỉ có một cuộc trò chuyện và các `id` không bị trùng. Khung lấy số tin chưa đọc từ chuông thông báo. Sự kiện
HTMX trong khung không đi ra `document`, trừ lỗi, để không chạm vào script của trang đang xem.

Trang Chat (`/groups`, `/groups/{id}`) và khung nhỏ dùng chung danh sách `_chat_list.html`, dữ liệu lấy từ
`groups/conversations.py`. Chat riêng là một nhóm đúng hai người (ADR-0022). Danh sách tải lại khi chuông báo có tin
mới, hoặc khi server hay script phát sự kiện `conversations-changed`.

Trạng thái hoạt động tính ở `groups/presence.py` từ `user.last_active_at` (ADR-0036), hiện bằng các macro trong
`_presence.html`. Trang đang mở làm mới mọi chấm và dòng trạng thái cùng lúc, mỗi khi
`activity.js` báo xong là trang đang được dùng (`POST /activity`).

Chat còn mở được ở cửa sổ riêng (`/groups/window`, ADR-0026). Đó là một trang chỉ có khung chat, dùng lại
`chat-window.js` và các mảnh HTML của khung nhỏ. Cửa sổ và các trang đang mở báo cho nhau qua `BroadcastChannel`
tên `chat`; các loại tin ghi ở đầu `chat-window.js`.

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
