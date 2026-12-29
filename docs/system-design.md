# System design

Tài liệu này trả lời câu hỏi "làm thế nào" cho các yêu cầu trong [requirements.md](requirements.md):
hệ thống gồm những phần nào, dữ liệu trông ra sao, các luồng chính chạy thế nào, và vì sao chọn cách
này mà không chọn cách khác. Cấu trúc code (các lớp `core`, `web`, `modules`, `ai`) đã có trong
[architecture.md](architecture.md); tài liệu này xây tiếp trên nền đó.

- Trạng thái: Bản nháp, chờ chủ dự án duyệt
- Ngày: 2026-12-17

## 1. Cách đọc tài liệu này

Dự án này có hai mục tiêu ngang nhau: làm ra app dùng được, và **hiểu sâu** từng quyết định. Vì vậy
mỗi quyết định được viết theo cùng một khuôn:

1. **Vấn đề**: điều gì khiến phải quyết định.
2. **Các phương án**: ít nhất hai, kèm điểm mạnh, điểm yếu.
3. **Chọn**: phương án được chọn và điều kiện khiến ta đổi ý sau này.
4. **Kiến thức**: khái niệm nền đằng sau, để áp dụng được ở dự án khác.

Quyết định đủ lớn thì được ghi thành ADR riêng (từ ADR-0005 đến ADR-0009). Cuối tài liệu có mục
**Tự kiểm tra**: nếu trả lời được các câu đó mà không nhìn lại, kiến thức đã thành của mình.

Sơ đồ viết bằng [Mermaid](https://mermaid.js.org/), GitHub tự vẽ khi xem file.

## 2. Bối cảnh hệ thống

Mô tả theo [mô hình C4](https://c4model.com/): đi từ ngoài vào trong, mỗi tầng phóng to một phần của
tầng trước. Ở đây chỉ cần hai tầng đầu.

### 2.1. Tầng 1: hệ thống và thế giới bên ngoài

```mermaid
flowchart LR
    user([Chủ app<br/>điện thoại, laptop])
    stoa[Stoa Keep<br/>web app]
    ai[Nhà cung cấp AI<br/>chưa chọn, #22]
    sentry[Sentry<br/>theo dõi lỗi]
    storage[Object storage<br/>lưu backup]

    user -- HTTPS, trình duyệt --> stoa
    stoa -- chỉ khi người dùng bấm --> ai
    stoa -- lỗi, không kèm nội dung --> sentry
    stoa -- pg_dump hằng ngày --> storage
```

### 2.2. Tầng 2: các container

"Container" trong C4 là một thứ chạy riêng (process, database), không nhất thiết là Docker container.

```mermaid
flowchart TB
    browser[Trình duyệt<br/>HTML + HTMX + Alpine.js]
    subgraph render[Render Free]
        app[App FastAPI<br/>một process, uvicorn]
        scheduler[APScheduler<br/>chạy trong cùng process]
    end
    db[(PostgreSQL 17<br/>Neon Free)]
    actions[GitHub Actions<br/>CI/CD, backup]

    browser -- request HTML, partial HTMX --> app
    app -- SQL qua SQLModel --> db
    scheduler -. việc định kỳ .-> db
    actions -- deploy image, chạy migration --> app
    actions -- pg_dump --> db
```

> **Kiến thức: vì sao HTMX trả về HTML chứ không phải JSON?** Với SPA (React), server trả JSON và
> trình duyệt tự dựng HTML; trạng thái giao diện nằm ở client. Với HTMX, server trả sẵn **mảnh HTML**
> (*partial*) và HTMX thay nó vào trang; trạng thái nằm ở server. Kiểu này gọi là *hypermedia-driven*.
> Đổi lại: không cần build JS, không có hai codebase, logic hiển thị ở một chỗ. Mất đi: giao diện
> offline phức tạp và tương tác rất nhiều trạng thái (kéo thả lịch) khó hơn.

## 3. Ước lượng tải và dung lượng

Trước khi thiết kế, ước lượng nhanh bằng giấy bút (*back-of-the-envelope*) để biết nút thắt thật sự
nằm ở đâu, tránh tối ưu thứ không cần.

**Dữ liệu một user mỗi ngày** (tính cả dữ liệu dòng, chưa tính index):

| Loại | Số lượng | Kích thước mỗi dòng | Tổng |
|---|---|---|---|
| Khoản chi | 5 | khoảng 150 B | 750 B |
| Bài suy ngẫm | 1 | khoảng 2 KB chữ | 2 KB |
| Việc cần làm | 5 | khoảng 200 B | 1 KB |
| Sự kiện | 1 | khoảng 300 B | 300 B |
| **Cộng** | | | **khoảng 4 KB/ngày** |

Một năm: 4 KB x 365 = khoảng 1,5 MB. Nhân 2 đến 3 lần cho index và phần đầu dòng của Postgres: khoảng
4 MB/user/năm, đạt NFR-08. Neon Free có 1 GB, đủ cho khoảng 250 user-năm.

**Lưu lượng**: một buổi tối khoảng 50 request. Kể cả 1.000 user: 50.000 request/ngày, trung bình 0,6
request/giây; dồn vào 21h đến 23h thì đỉnh khoảng 6 request/giây.

**Đo tải** trên bản sao giới hạn CPU và bộ nhớ như Render, mỗi người bấm một lần mỗi 5 đến 15 giây: gói Free
(0,1 CPU) còn nhanh với 40 người dùng cùng lúc và chậm dần từ khoảng 50; gói 0,5 CPU còn nhanh với 250 người.
Bản sao không có độ trễ mạng tới Neon nên số thật có thể thấp hơn. App dùng tối đa 20 kết nối database, và
kiểm tra mật khẩu lần lượt từng người để tiết kiệm bộ nhớ.

**Kết luận**: thông lượng không phải vấn đề trong nhiều năm. Nút thắt thật là **khởi động lạnh** của
Render Free và **giới hạn số kết nối** của Neon Free (nên dùng endpoint có *connection pooling* của
Neon). Vì vậy thiết kế ưu tiên sự đơn giản và đúng đắn của dữ liệu, không ưu tiên cache hay scale ngang.

> **Kiến thức: thứ tự lớn của các con số.** Đọc 1 MB từ RAM khoảng 0,25 ms; một truy vấn Postgres có
> index khoảng 1 ms; một vòng mạng trong cùng vùng khoảng 0,5 ms; giữa hai châu lục khoảng 150 ms.
> Server Render và Neon nên ở **cùng một vùng**, nếu không mỗi truy vấn tốn thêm hàng chục ms, và một
> trang có 10 truy vấn sẽ chậm thấy rõ.

## 4. Mô hình dữ liệu

### 4.1. Quy ước chung cho mọi bảng

| Quy ước | Lý do |
|---|---|
| Tên bảng là danh từ số ít, có tiền tố theo module: `expense`, `expense_category`, `schedule_task` | Nhìn tên bảng biết module nào sở hữu |
| Khóa chính `id bigint generated always as identity` | Xem mục 5.2 |
| Mọi bảng nghiệp vụ có `user_id bigint not null references "user"(id) on delete cascade` | Xem mục 5.1 |
| `created_at`, `updated_at` kiểu `timestamptz not null default now()` | Thời điểm luôn kèm múi giờ, lưu UTC |
| Ràng buộc nghiệp vụ viết thành `CHECK`, `UNIQUE` trong database, không chỉ trong code | Xem mục 5.9 |
| Index phục vụ truy vấn thật, bắt đầu bằng `user_id` | Mọi truy vấn đều lọc theo user trước |

> **Kiến thức: một module sở hữu bảng của mình.** Chỉ code trong `modules/expenses/` được đọc và ghi
> bảng `expense`. Module khác muốn số liệu chi tiêu thì hỏi qua giao diện (mục 6.3), không `SELECT`
> thẳng. Đây là cùng nguyên tắc với *database per service* trong microservice, nhưng áp dụng trong một
> database duy nhất. Nhờ vậy sau này tách module ra không phải gỡ những truy vấn chéo.

### 4.2. Sơ đồ quan hệ

```mermaid
erDiagram
    user ||--o{ user_session : "đăng nhập"
    user ||--o| user_avatar : "ảnh đại diện"
    user ||--o{ expense_category : "sở hữu"
    user ||--o{ expense : "sở hữu"
    expense_category ||--o{ expense : "phân loại"
    user ||--o{ reflection_entry : "viết"
    user ||--o{ schedule_task : "sở hữu"
    user ||--o{ schedule_event : "sở hữu"
    user ||--o{ group_membership : "tham gia"
    user_group ||--o{ group_membership : "gồm"
    user ||--o{ people_search_miss : "tìm người không ra ai"
    user ||--o{ friendship : "gửi hoặc nhận lời mời"
    user ||--o{ user_block : "chặn hoặc bị chặn"
    user_group ||--o{ group_message : "chứa"
    user ||--o{ group_message : "gửi"
    group_message ||--o| group_image : "kèm ảnh"
    group_message ||--o| group_link_preview : "thẻ xem trước của link"
    group_message ||--o{ message_reaction : "nhận"
    user ||--o{ message_reaction : "thả"
    user_group ||--o| group_avatar : "ảnh nhóm"
    user |o--o{ shared_emoji : "thêm vào kho chung"
    user_group ||--o{ group_expense : "chi chung"
    user ||--o{ group_expense : "trả"
    group_expense ||--o{ group_expense_share : "chia thành"
    user ||--o{ group_expense_share : "gánh"
    user ||--o{ feedback_message : "gửi"
    schedule_event ||--o{ schedule_event_exception : "ngoại lệ của lần lặp"

    user {
        bigint id PK
        text email UK
        text password_hash "chuỗi rỗng là chưa có mật khẩu"
        text google_subject UK "mã tài khoản Google đã nối, trống là chưa nối (ADR-0033)"
        text timezone "IANA, ví dụ Asia/Ho_Chi_Minh"
        smallint day_start_hour "giờ cắt ngày logic, mặc định 4"
        char3 default_currency "ISO 4217, mặc định VND"
        boolean is_admin "mặc định false, chỉ đổi bằng lệnh grant-admin"
        boolean must_change_password "đang dùng mật khẩu tạm"
        timestamptz locked_at "có giá trị là đang bị khóa"
        timestamptz last_active_at
        boolean shows_activity_status "tắt là ẩn trạng thái hoạt động (ADR-0036)"
        text display_name "trống thì dùng phần trước @ của email"
        text avatar_version "SHA-256 của ảnh, trống là chưa có ảnh"
        timestamptz email_verified_at "trống là chưa xác minh, vẫn đăng nhập được (ADR-0019)"
        text color_mode "light, dark hoặc system, mặc định light (ADR-0025)"
        text scene_theme_key "chủ đề tự chọn, trống là theo lịch chung"
        boolean has_large_text
        boolean has_still_scene
        text own_inscription "câu tự khắc, trống là lời chào của chủ đề"
    }
    pending_signup {
        bigint id PK
        bytea token_hash UK "SHA-256 của token trong cookie"
        text email "chưa phải tài khoản, nên nhiều dòng trùng email được"
        text password_hash
        bytea code_hash "HMAC của mã 6 số"
        timestamptz code_sent_at "mã hết hạn sau 15 phút"
        int sent_code_count
        int wrong_code_count
        timestamptz created_at "quá một giờ thì hết tác dụng"
    }
    user_avatar {
        bigint user_id PK, FK
        bytea image "WebP vuông 384 điểm, đã mã hóa lại (ADR-0012)"
    }
    site_settings {
        int id PK "luôn là 1"
        boolean allows_signup "chưa có dòng nào thì theo STOA_SIGNUP_ENABLED"
    }
    admin_action {
        bigint id PK
        timestamptz created_at
        text admin_email "email, không phải khóa ngoại, để còn lại khi tài khoản bị xóa"
        text action
        text target_email
        text detail "chủ đề cảnh nền nào, đổi thành gì"
    }
    scene_theme_setting {
        text theme_key PK "chỉ có dòng khi admin đã chỉnh chủ đề đó"
        boolean is_enabled
        int days_before "mùa thì để trống"
        int days_after
    }
    scene_theme_choice {
        int id PK "luôn là 1; không có dòng nào nghĩa là tự động theo lịch"
        text theme_key
        date shown_until "để trống là tới khi đổi lại"
    }
    user_session {
        bigint id PK
        bigint user_id FK
        bytea token_hash UK "SHA-256 của token, không lưu token gốc"
        timestamptz expires_at
        timestamptz last_seen_at
    }
    login_attempt_counter {
        bytea key_hash PK "HMAC của IP hoặc email, không lưu giá trị gốc (ADR-0014)"
        int attempt_count
        timestamptz window_started_at "quá 15 phút thì đếm lại từ đầu"
    }
    people_search_miss {
        bigint id PK
        bigint user_id FK
        bytea query_hash "HMAC của chữ đã gõ, không lưu chữ gốc (ADR-0046)"
        timestamptz created_at "chỉ tính trong 24 giờ"
    }
    expense_category {
        bigint id PK
        bigint user_id FK
        text name "đã mã hóa, service giữ không trùng"
        smallint sort_order
        boolean is_archived
        boolean is_builtin "có sẵn, không đổi tên hay xóa được"
        boolean is_fallback "danh mục Khác, một cho mỗi user"
        text icon "khóa của hình, xem category_icons.py"
    }
    expense {
        bigint id PK
        bigint user_id FK
        bigint category_id FK
        text amount_minor "số lớn hơn 0, đơn vị nhỏ nhất, đã mã hóa"
        char3 currency
        date spent_on "ngày logic"
        text note "đã mã hóa (ADR-0050)"
    }
    reflection_entry {
        bigint id PK
        bigint user_id FK
        date entry_date "UNIQUE theo user"
        text did_well "bốn ô chữ đều đã mã hóa"
        text could_improve
        text do_differently
        text free_text
        text mood "1 đến 5, có thể trống, đã mã hóa"
        integer version "khóa lạc quan"
    }
    schedule_task {
        bigint id PK
        bigint user_id FK
        text title "đã mã hóa, cả ghi chú"
        text note
        text status "todo, done, cancelled"
        date due_on "hạn chót, có thể trống"
        date planned_for "ngày định làm, có thể trống"
        timestamptz completed_at
    }
    feedback_message {
        bigint id PK
        bigint user_id FK
        text kind "idea, problem, other"
        text content "tối đa 2.000 ký tự"
        timestamptz handled_at "trống là admin chưa xử lý"
    }
    friendship {
        bigint id PK
        bigint user_id FK "người gửi lời mời"
        bigint receiver_id FK
        text pair_key UK "hai id, số nhỏ trước (ADR-0034)"
        timestamptz accepted_at "trống là còn chờ đồng ý"
    }
    user_block {
        bigint id PK
        bigint user_id FK "người chặn"
        bigint blocked_user_id FK
        text pair_key UK "duy nhất cùng user_id (ADR-0051)"
    }
    schedule_event {
        bigint id PK
        bigint user_id FK
        text title "đã mã hóa"
        timestamptz starts_at "sự kiện có giờ"
        timestamptz ends_at
        date start_date "sự kiện cả ngày"
        date end_date
        text timezone "múi giờ để tính lần lặp"
        text recurrence_rule "RRULE theo RFC 5545"
        date recurrence_ends_on "tính sẵn để lọc nhanh"
    }
    schedule_event_exception {
        bigint id PK
        bigint event_id FK
        date original_date "UNIQUE theo event"
        boolean is_cancelled
        text title "tên riêng của lần này, đã mã hóa"
        timestamptz starts_at
        timestamptz ends_at
        date start_date
        date end_date
    }
```

Các cột `created_at`, `updated_at` có ở mọi bảng nhưng không vẽ để sơ đồ gọn.

### 4.3. Ghi chú theo từng bảng

**`expense`**
- `amount_minor` là số nguyên theo đơn vị nhỏ nhất của loại tiền (xem [ADR-0005](adr/0005-money-storage.md)).
- `spent_on` là `date`, không phải `timestamptz`: người dùng nghĩ "tôi tiêu 50 nghìn hôm thứ Ba",
  không nghĩ "lúc 14:32:07 UTC".
- `category_id` dùng `on delete restrict`: database không cho xóa danh mục còn khoản chi. Giao diện gợi ý
  ẩn (`is_archived`) để thống kê tháng cũ giữ nguyên tên; muốn xóa hẳn thì người dùng chọn danh mục khác
  để nhận các khoản chi, service chuyển rồi xóa trong cùng một transaction.
- Danh mục có sẵn (`is_builtin`) không đổi tên hay xóa được, chỉ ẩn được; service kiểm tra điều này. Mỗi
  user có đúng một danh mục `is_fallback` tên "Khác" (unique index một phần): luôn ở cuối, không ẩn được,
  nên luôn còn nơi để chuyển khoản chi tới.
- `icon` chỉ là khóa; hình vẽ, tên gọi và màu nằm trong `modules/expenses/category_icons.py`, nên đổi nét vẽ
  hay màu không cần migration.
- Index `(user_id, spent_on)` phục vụ cả xem theo ngày, theo tháng (lọc khoảng ngày) và tổng kết ngày.

**`reflection_entry`**
- `UNIQUE (user_id, entry_date)` bảo đảm REF-01 ở tầng database: kể cả hai request lưu cùng lúc
  cũng không tạo được hai bài cho một ngày. Request đến sau bị
  ràng buộc này chặn và được xử lý như một lần sửa trùng (mục 5.7).
- `version` phục vụ REF-05 (mục 5.7).
- Ba câu hỏi là ba cột riêng chứ không gộp vào một cột JSON: chúng cố định, cần tìm kiếm và thống kê
  độ dài. Nếu sau này người dùng tự định nghĩa câu hỏi, lúc đó mới cân nhắc bảng câu hỏi riêng.

**`schedule_task`**
- Tách `due_on` (phải xong trước ngày nào) và `planned_for` (định làm ngày nào). Đây là hai khái niệm
  khác nhau mà app to-do đơn giản hay gộp làm một; SCH-02 và SCH-03 cần cả hai.
- Việc bỏ đi giữ `status = 'cancelled'` nên hoàn tác được; người dùng xóa hẳn từ danh sách việc đã bỏ.
- Index `(user_id, planned_for)` và một *partial index* `(user_id, due_on) WHERE status = 'todo'`.

**`schedule_event`**
- Sự kiện có giờ dùng `starts_at`, `ends_at`; sự kiện cả ngày dùng `start_date`, `end_date`. Một
  `CHECK` bảo đảm đúng một trong hai cặp có giá trị. Lý do ở mục 5.4. `end_date` tính cả ngày đó.
- Sự kiện lặp: xem [ADR-0008](adr/0008-recurring-events.md) và mục 6.5.

**`user_group`, `group_membership`, `group_message`** (thử nghiệm, [ADR-0016](adr/0016-shared-group-data.md))
- Dữ liệu dùng chung: quyền đọc theo `group_membership`, không theo `user_id` của dòng.
- `group_membership.muted_until` là lúc hết tắt thông báo, `is_muted` là tắt tới khi tự bật lại (ADR-0045).
- `group_membership.debts_reminded_at` là lần gần nhất người này nhắc những người nợ mình trong nhóm; 24 giờ sau mới nhắc
  lại được (ADR-0047).
- `group_membership.last_opened_at` là lần gần nhất mở cuộc trò chuyện, để máy tính mở lại đúng cuộc đó (ADR-0038).
- Ai đã xem tin tính từ `last_read_revision` của người đã có `last_opened_at`, không có bảng riêng (ADR-0039).
- `group_message.deleted_at` có giá trị thì nội dung đã xóa hẳn, dòng chỉ còn để hiện ô "Tin nhắn đã thu hồi".
- `group_message.edited_at` là lần sửa gần nhất, nội dung cũ không được giữ; `is_forwarded` là tin chuyển tiếp (ADR-0041).
- `last_revision` của nhóm tăng theo mỗi lần gửi, sửa, xóa tin hoặc đổi cảm xúc; mỗi tin giữ số lúc tạo và số
  lúc đổi gần nhất, để trình duyệt hỏi đúng phần thay đổi sau lần trước.
- `group_image` tách riêng để đọc danh sách tin không kéo theo nội dung ảnh; `byte_size` để tính mức trần
  ([ADR-0017](adr/0017-group-image-storage.md)).
- `group_avatar` mỗi nhóm một dòng, xử lý ảnh như `user_avatar` (ADR-0012); `user_id` là người đặt, xóa tài khoản đó
  thì ảnh mất theo. Chỉ thành viên xem được. Không tính vào mức trần vì mỗi ảnh chỉ vài chục KB.
- `message_reaction` lưu tên emoji, không lưu id: emoji có sẵn là file trong `web/static/emoji/`, không nằm
  trong database, và tên là duy nhất trong kho nên cũng dùng cho cách viết `:tên:` trong tin.
- `group_message.body` và `group_image.content` được mã hóa trước khi lưu
  ([ADR-0031](adr/0031-message-encryption-at-rest.md)); `byte_size` là cỡ ảnh trước khi mã hóa.
- `shared_emoji` là kho chung, không thuộc nhóm nào; `added_by` trống khi người thêm đã bị xóa tài khoản
  ([ADR-0040](adr/0040-shared-emoji-library.md)). `group_emoji` là bảng cũ, chỉ giữ cho rollback.
- `shared_emoji.byte_size` và `group_link_preview.byte_size` tính chung mức trần với `group_image`.
- `group_link_preview` là thẻ của link đầu tiên trong tin, tạo sau khi gửi vài giây; chữ, link và ảnh đều được
  mã hóa ([ADR-0037](adr/0037-link-previews.md)).
- `group_expense.user_id` là người trả, `recorded_by` là người ghi. Số nợ cộng từ `group_expense_share`, không
  lưu sẵn; lần trả nợ là khoản có `is_settlement` ([ADR-0018](adr/0018-group-expenses.md)).
- `group_message.expense_id` là hóa đơn hoặc lần trả nợ mà dòng báo mở ra. `group_expense_share.settlement_id` là lần
  trả đã bao gồm phần đó. Cả hai không có khóa ngoại. `group_expense.is_netted_in_group` là khoản còn tính nợ kiểu cũ
  ([ADR-0047](adr/0047-group-bills-in-chat.md)). `group_expense.received_confirmed_at` trống ở một lần trả nợ là còn chờ
  người nhận xác nhận số tiền ([ADR-0053](adr/0053-received-payment-confirmation.md)).

> **Kiến thức: partial index.** Index chỉ chứa những dòng thỏa điều kiện `WHERE`. Việc đã xong chiếm
> phần lớn bảng theo thời gian nhưng hiếm khi được truy vấn theo hạn chót, nên bỏ chúng khỏi index
> giúp index nhỏ và nhanh hơn. Truy vấn phải có cùng điều kiện thì Postgres mới dùng index này.

## 5. Quyết định xuyên suốt

### 5.1. Ai sở hữu dữ liệu

**Vấn đề.** Hôm nay một user, mai có thể nhiều user (requirements mục 2). Lỗi rò dữ liệu giữa các
user (*IDOR*: đổi `/expenses/12` thành `/expenses/13` và đọc được của người khác) là một trong những
lỗi bảo mật phổ biến nhất.

**Các phương án.**

| Phương án | Ưu | Nhược |
|---|---|---|
| A. Không có `user_id`, thêm sau | Đơn giản lúc đầu | Migration dữ liệu thật về sau, dễ sót truy vấn |
| B. `user_id` ở mọi bảng, service luôn nhận `user_id` và lọc | Rõ ràng, test được | Quên một chỗ là rò, phải dựa vào kỷ luật và test |
| C. B cộng Row-Level Security (RLS) của Postgres | Database tự chặn dù code quên | Phức tạp hơn: phải đặt biến phiên mỗi request, migration và test khó hơn |
| D. Mỗi user một schema hoặc database | Cô lập tuyệt đối | Quá nặng cho quy mô này, migration nhân theo số user |

**Chọn: B ngay bây giờ, C khi mở cho user thứ hai.** Mọi hàm service nhận `user_id` làm tham số bắt
buộc; mọi truy vấn lấy một bản ghi theo `id` đều kèm `user_id`. Không tìm thấy thì trả 404 (không trả
403, để không lộ rằng bản ghi tồn tại). Có test riêng (NFR-07): tạo hai user, user A gọi mọi route
với `id` của user B, tất cả phải ra 404. Chi tiết ở [ADR-0007](adr/0007-data-ownership-and-identifiers.md).

> **Kiến thức: multi-tenancy.** Mỗi user (hoặc mỗi công ty) là một *tenant*. Ba mô hình phổ biến:
> chung bảng có cột tenant (phương án B, C), mỗi tenant một schema, mỗi tenant một database. Đi từ
> trái sang phải: cô lập tốt hơn, chi phí vận hành cao hơn. Phần lớn SaaS bắt đầu bằng chung bảng.

### 5.2. Khóa chính

**Vấn đề.** Kiểu khóa chính ảnh hưởng tới hiệu năng index, URL và khả năng ghép dữ liệu.

| Phương án | Ưu | Nhược |
|---|---|---|
| `bigint identity` (tăng dần) | 8 byte, index B-tree chèn cuối nên nhanh, dễ đọc khi debug | Lộ số lượng bản ghi qua URL; phải hỏi database mới có id |
| UUID v4 (ngẫu nhiên) | Tạo được ở bất kỳ đâu, không đoán được | 16 byte; chèn ngẫu nhiên vào B-tree làm phân mảnh index |
| UUID v7 (theo thời gian, [RFC 9562](https://www.rfc-editor.org/rfc/rfc9562)) | Tạo ở đâu cũng được, chèn gần cuối index như bigint | 16 byte; Postgres 17 chưa có hàm sinh sẵn (Postgres 18 mới có `uuidv7()`) |

**Chọn: `bigint identity`.** Lộ số lượng bản ghi không có hại khi mọi truy cập đã kiểm tra quyền sở
hữu (mục 5.1); không có nhu cầu sinh id ngoài database (không offline, không đồng bộ nhiều nơi). Đổi
sang UUID v7 khi có app offline hoặc cần gộp dữ liệu từ nhiều nguồn.

> **Kiến thức: vì sao UUID v4 làm chậm ghi.** B-tree giữ khóa theo thứ tự. Khóa tăng dần luôn chèn vào
> trang cuối, trang đó nằm sẵn trong bộ nhớ. Khóa ngẫu nhiên chèn vào trang bất kỳ, phải đọc trang đó
> lên và thường phải tách trang, nên index to ra và cache kém đi. UUID v7 đặt thời gian ở đầu để lấy
> lại tính tăng dần.

### 5.3. Lưu tiền

**Vấn đề.** `0.1 + 0.2 == 0.30000000000000004` trong mọi ngôn ngữ dùng số thực dấu phẩy động.

| Phương án | Ưu | Nhược |
|---|---|---|
| `float` / `double precision` | Tiện | Sai số làm tròn, cộng dồn lệch; **không bao giờ dùng cho tiền** |
| `numeric(14, 2)` + `Decimal` trong Python | Chính xác, đọc tự nhiên | Số chữ số thập phân cố định cho mọi loại tiền; chậm hơn số nguyên |
| `bigint` theo đơn vị nhỏ nhất + cột `currency` | Chính xác, nhanh, đúng cho mọi loại tiền | Phải đổi đơn vị khi hiển thị và khi nhập |

**Chọn: `bigint` + `currency`** ([ADR-0005](adr/0005-money-storage.md)). VND có 0 chữ số thập phân nên
50.000 đồng lưu là `50000`; USD có 2 nên 12,34 USD lưu là `1234`. Số chữ số lấy theo ISO 4217. Phép
chia (ví dụ chia đều một hóa đơn) làm bằng số nguyên và phân phần dư rõ ràng.

> **Kiến thức: mẫu Money.** Martin Fowler mô tả [Money](https://martinfowler.com/eaaCatalog/money.html)
> là một *value object* gồm số tiền và loại tiền, không bao giờ tách rời. Cộng hai Money khác loại tiền
> phải báo lỗi chứ không lặng lẽ cộng số. Trong code ta sẽ có một kiểu `Money` nhỏ trong `core/` để
> mọi module dùng chung.

### 5.4. Thời gian và ngày logic

**Vấn đề.** App có ba loại "thời gian" khác nhau về bản chất, và một chuyện riêng của app nhật ký:
người dùng hay viết tổng kết lúc 0h30, khi đó theo lịch đã sang ngày mới.

| Loại | Ví dụ | Lưu bằng |
|---|---|---|
| Thời điểm tuyệt đối | Lúc đăng nhập, lúc tạo bản ghi, giờ bắt đầu cuộc họp | `timestamptz` (UTC) |
| Ngày theo lịch, không gắn giờ | Ngày tiêu tiền, ngày của bài suy ngẫm, sự kiện cả ngày | `date` |
| Quy tắc theo giờ địa phương | "Mỗi thứ Hai lúc 9h sáng giờ Hà Nội" | RRULE + tên múi giờ IANA |

**Chọn** ([ADR-0006](adr/0006-time-and-logical-day.md)):
- Ngày logic = ngày của (giờ địa phương hiện tại trừ `day_start_hour` giờ). Với giờ cắt 4h: 0h30 ngày
  17 vẫn là ngày 16; 4h00 ngày 17 mới là ngày 17. Một hàm duy nhất `logical_today(user)` trong `core/`,
  mọi module gọi hàm này. Việc này mở rộng issue #16.
- Sự kiện cả ngày lưu `date`, không lưu nửa đêm UTC.

> **Kiến thức: cái bẫy "nửa đêm UTC".** Nếu lưu sự kiện cả ngày 20/12 là `2026-12-20 00:00 UTC`, người
> ở Việt Nam thấy đúng (7h sáng ngày 20), nhưng người ở Mỹ thấy nó rơi vào ngày 19. Một ngày theo lịch
> không phải một thời điểm; ép nó thành thời điểm là tự tạo lỗi.

> **Kiến thức: vì sao cần tên múi giờ chứ không chỉ độ lệch +07:00.** Độ lệch thay đổi theo giờ mùa
> hè (DST) và theo luật từng nước. "9h sáng thứ Hai giờ New York" là 13:00 UTC vào mùa hè nhưng 14:00
> UTC vào mùa đông. Việt Nam không có DST, nhưng thiết kế đúng từ đầu thì không phải sửa khi có user ở
> nơi khác.

### 5.5. Sự kiện lặp lại

**Vấn đề.** "Họp nhóm mỗi thứ Hai, trừ tuần nghỉ Tết, và tuần sau dời sang thứ Ba" phải lưu thế nào?

| Phương án | Ưu | Nhược |
|---|---|---|
| A. Tạo sẵn từng lần lặp thành một dòng | Truy vấn đơn giản; sửa một lần chỉ là sửa một dòng | Lặp vô hạn thì tạo tới bao giờ? Sửa cả chuỗi phải sửa hàng trăm dòng |
| B. Lưu quy tắc (RRULE), tính các lần lặp khi đọc | Một dòng cho cả chuỗi, chuẩn chung với Google Calendar, iCal | Tính toán khi đọc; cần bảng ngoại lệ |
| C. Kết hợp: lưu quy tắc, tạo sẵn N tuần tới bằng việc chạy nền | Đọc nhanh | Hai nguồn sự thật, phải đồng bộ khi sửa quy tắc |

**Chọn: B** ([ADR-0008](adr/0008-recurring-events.md)). Quy tắc theo [RFC 5545](https://datatracker.ietf.org/doc/html/rfc5545)
(ví dụ `FREQ=WEEKLY;BYDAY=MO`), tính bằng `dateutil.rrule` trong múi giờ của sự kiện. Ngoại lệ (hủy
hoặc dời một lần) lưu ở `schedule_event_exception`, nhận diện bằng ngày gốc của lần đó.
Cột `recurrence_ends_on` tính sẵn từ `UNTIL`/`COUNT` để truy vấn lọc nhanh những chuỗi còn hiệu lực.
Với khoảng 1 sự kiện/ngày, tính một tuần mất dưới 1 ms, nên phương án C chưa cần.

### 5.6. Phiên đăng nhập

**Vấn đề.** Issue #17 đang ghi "session cookie ký bằng `STOA_SECRET_KEY`". Có hai cách hiểu, khác nhau
về khả năng thu hồi.

| Phương án | Ưu | Nhược |
|---|---|---|
| A. Cookie ký sẵn chứa `user_id` (stateless, như `SessionMiddleware` của Starlette) | Không cần bảng, không truy vấn database | Không thu hồi được một phiên: mất điện thoại thì phiên đó sống tới khi hết hạn, trừ khi đổi secret key (đăng xuất mọi nơi) |
| B. Cookie chứa token ngẫu nhiên, database lưu hash của token (`user_session`) | Đăng xuất thật, "đăng xuất mọi thiết bị", xem danh sách phiên | Thêm một truy vấn mỗi request (có index, khoảng 1 ms) |
| C. JWT | Hợp với nhiều service xác thực độc lập | Cùng vấn đề thu hồi như A; phức tạp không cần thiết cho một app server-rendered |

**Đề xuất: B** (câu hỏi Q3 trong requirements). Token 32 byte ngẫu nhiên (`secrets.token_urlsafe`),
database chỉ lưu SHA-256 của token để kẻ đọc được database không dùng được token. Nếu chủ dự án đồng ý,
cập nhật tiêu chí của #17 trước khi làm.

**Thời hạn.** Phiên hết hạn khi bỏ không dùng quá `STOA_SESSION_DAYS` ngày (mặc định 14). Mỗi lần dùng
app, hạn trong `expires_at` được dời tiếp, ghi nhiều nhất 5 phút một lần. Không có mốc tối đa ở server,
nên ai dùng đều thì không phải đăng nhập lại, trừ khi cookie hết hạn sau 400 ngày (mức tối đa trình duyệt
cho phép). Đổi lại, phiên bị đánh cắp cũng sống tiếp chừng nào còn được dùng; muốn cắt thì đổi mật khẩu,
vì đổi mật khẩu đăng xuất mọi thiết bị.

> **Kiến thức: stateless và stateful session.** Stateless (A, C) đẩy trạng thái về phía client và đổi
> lấy việc không kiểm soát được nó sau khi phát ra. Stateful (B) giữ quyền kiểm soát ở server và trả
> giá bằng một lần tra cứu. Với app một server và dữ liệu nhạy cảm như nhật ký, kiểm soát quan trọng
> hơn một mili giây.

### 5.7. Sửa cùng lúc trên hai thiết bị

**Vấn đề.** Mở bài suy ngẫm trên laptop, quên đóng, tối viết tiếp trên điện thoại. Laptop tự lưu nháp
bản cũ và ghi đè mất phần vừa viết (*lost update*).

| Phương án | Ưu | Nhược |
|---|---|---|
| Ghi đè, bản sau thắng | Không phải làm gì | Mất chữ âm thầm, đúng điều REF-02 muốn tránh |
| Khóa bi quan (khóa bài khi đang sửa) | Không bao giờ xung đột | Quên đóng tab là khóa mãi; phải có hết hạn khóa |
| Khóa lạc quan (cột `version`) | Không khóa gì; phát hiện xung đột khi lưu | Phải có giao diện xử lý xung đột |

**Chọn: khóa lạc quan cho `reflection_entry`.** Form gửi kèm `version` đang có. Lệnh lưu là
`UPDATE ... SET ..., version = version + 1 WHERE id = :id AND user_id = :user_id AND version = :version`.
Không dòng nào được cập nhật nghĩa là đã có bản mới hơn: trả về 409 và hiện cả hai bản để người dùng
chọn. Trang viết trả `Cache-Control: no-store` và form đặt `autocomplete="off"`: nếu trình duyệt tự điền lại
chữ cũ vào trang mang `version` mới thì khóa này không phát hiện được. Khoản chi và việc cần làm ngắn, sửa nhanh, nên dùng "bản sau thắng" là đủ.

> **Kiến thức: kiểm tra và ghi trong một câu lệnh.** Nếu đọc `version` lên kiểm tra trong Python rồi mới
> `UPDATE`, giữa hai bước một request khác vẫn chen vào được (*race condition*). Đặt điều kiện ngay
> trong `WHERE` khiến việc kiểm tra và ghi là một thao tác nguyên tử trong database.

### 5.8. Xóa hẳn hay xóa mềm

| Phương án | Ưu | Nhược |
|---|---|---|
| Xóa hẳn (`DELETE`) | Đơn giản, đúng với quyền được xóa dữ liệu | Lỡ tay là mất, chỉ còn backup |
| Xóa mềm (cột `deleted_at`) | Có thùng rác, khôi phục được | Mọi truy vấn phải nhớ `WHERE deleted_at IS NULL`; `UNIQUE` phức tạp hơn; dữ liệu "đã xóa" vẫn còn |

**Đề xuất: xóa hẳn, có hộp xác nhận** (câu hỏi Q5). Lỡ tay thì khôi phục từ backup (RPO 24 giờ). Danh
mục chi tiêu là ngoại lệ: dùng `is_archived` vì nó còn được khoản chi cũ tham chiếu.

Khoản chi được xóa ngay, kèm nút "Hoàn tác" thay cho hộp xác nhận. Dữ liệu vẫn bị xóa hẳn: trang giữ nội
dung khoản vừa xóa và gửi lại qua `POST /expenses/restore`, nên khoản khôi phục có `id` mới.
`created_at` thì giữ nguyên, nhờ đó máy chủ nhận ra yêu cầu gửi lặp và không tạo thêm bản nữa.

### 5.9. Kiểm tra dữ liệu ở đâu

Kiểm tra ở cả ba tầng, mỗi tầng một mục đích:

| Tầng | Kiểm tra gì | Ví dụ |
|---|---|---|
| Trình duyệt | Phản hồi nhanh cho người dùng; không đáng tin | `<input type="number" min="1" required>` |
| Schema Pydantic | Kiểu, định dạng, giới hạn; trả lỗi dễ hiểu | `amount: int = Field(gt=0, le=10**12)` |
| Database | Bất biến không bao giờ được vi phạm, kể cả khi có bug hay script chạy tay | `CHECK (amount_minor > 0)`, `UNIQUE (user_id, entry_date)` |

> **Kiến thức: database là tuyến phòng thủ cuối.** Code thay đổi liên tục, có nhiều đường ghi dữ liệu
> (route, script, migration). Ràng buộc trong database là thứ duy nhất áp dụng cho mọi đường. Quy tắc
> "khoản chi phải lớn hơn 0" mà chỉ nằm trong Pydantic thì một script import sai vẫn ghi được số âm.

### 5.10. Tìm kiếm tiếng Việt (REF-06)

App đọc các bài của user rồi so từng chữ trong Python, không dùng full-text search của Postgres
([ADR-0023](adr/0023-reflection-search.md)). Gõ "tam trang" ra "tâm trạng"; gõ có dấu thì chỉ khớp đúng dấu đó.
Chữ cần tìm gửi bằng `POST`, vì log của máy chủ ghi lại cả đường dẫn (NFR-05).

## 6. Các luồng chính

### 6.1. Vòng đời một request

```mermaid
sequenceDiagram
    participant B as Trình duyệt
    participant M as Middleware
    participant R as router.py
    participant S as service.py
    participant D as PostgreSQL

    B->>M: GET /expenses?month=2026-12 (cookie phiên)
    M->>M: Kiểm tra host tin cậy, CSRF với POST (#15)
    M->>D: Tìm user_session theo hash của token
    D-->>M: user_id, còn hạn
    M->>R: request kèm current_user
    R->>R: Pydantic kiểm tra tham số
    R->>S: list_expenses(session, user_id, month)
    S->>D: SELECT ... WHERE user_id = :user_id AND spent_on BETWEEN ...
    D-->>S: các dòng
    S-->>R: list[ExpenseRead]
    R-->>B: HTML (cả trang, hoặc partial nếu có header HX-Request)
```

`router` không chứa logic nghiệp vụ; `service` không biết gì về HTTP. Nhờ vậy test chủ yếu viết cho
`service`, nhanh và không cần dựng request giả.

### 6.2. Ghi khoản chi nhanh (EXP-01)

```mermaid
sequenceDiagram
    participant B as Trình duyệt (HTMX)
    participant R as expenses/router.py
    participant S as expenses/service.py
    participant C as core/time
    participant D as PostgreSQL

    B->>R: POST /expenses/partials/quick-entry (line="bún bò 50k") mỗi khi ngừng gõ
    R-->>B: partial: app hiểu dòng này là gì
    B->>R: POST /expenses (line="bún bò 50k")
    R->>R: draft_from_line: số tiền, ngày, ghi chú, đoán danh mục
    R->>S: create_expense(session, user, draft)
    S->>C: logical_today(user)
    C-->>S: 2026-12-16 (vì mới 0h30 ngày 17)
    S->>D: INSERT INTO expense ... (CHECK amount_minor > 0)
    D-->>S: dòng mới
    S-->>R: ExpenseRead
    R-->>B: partial: một dòng mới + tổng ngày cập nhật (hx-swap-oob)
```

Mục tiêu dưới 10 giây: chỉ có một ô, trên điện thoại luôn nằm ở đáy màn hình (ADR-0048). Danh mục và ngày
app tự hiểu, chỉ mở ra khi cần đổi. Khoản hay ghi là các nút điền sẵn. Gửi xong thì ô xóa trắng và giữ con
trỏ để ghi tiếp.

### 6.3. Trang tổng kết cuối ngày (REV-01 đến REV-03)

Đây là bài toán kiến trúc thú vị nhất của app: trang cần số liệu của **ba module**, trong khi quy tắc
kiến trúc cấm module import lẫn nhau và cấm `web` import `modules`.

| Phương án | Ưu | Nhược |
|---|---|---|
| A. Một module `review` truy vấn thẳng bảng của các module khác | Nhanh làm | Phá quyền sở hữu bảng (mục 4.1); đổi schema chi tiêu là vỡ trang tổng kết |
| B. Cho `review` import service của các module | Dễ hiểu | Phá quy tắc không import chéo; dần thành mạng phụ thuộc chằng chịt |
| C. `core` định nghĩa giao diện "mục tổng kết"; mỗi module tự đăng ký; trang chỉ biết giao diện | Đúng ranh giới; thêm module mới không sửa trang | Thêm một lớp trừu tượng nhỏ |

**Chọn: C** ([ADR-0009](adr/0009-daily-review-composition.md)), kết hợp HTMX để mỗi mục tự tải:

```python
# core/daily_review.py
@dataclass(frozen=True)
class DailyReviewSection:
    key: str  # "expenses"
    title: str  # "Chi tiêu"
    order: int  # vị trí trên trang
    partial_path: str  # "/expenses/partials/daily-summary"
    scripts: tuple[str, ...] = ()  # file trong web/static/ mà mục cần
    is_in_scene: bool = False  # nằm trong cảnh đầu trang, như hiên đèn của việc trong ngày
    is_wide: bool = False
    is_today_only: bool = False  # "Chọn việc cho ngày mai" ẩn khi xem ngày cũ


def register_section(section: DailyReviewSection) -> None: ...
def sections() -> list[DailyReviewSection]: ...
```

```mermaid
sequenceDiagram
    participant B as Trình duyệt
    participant W as web/review.py
    participant Reg as core/daily_review
    participant E as expenses
    participant T as schedule
    participant F as reflection

    Note over Reg: main.py đăng ký mục của từng module lúc khởi động
    B->>W: GET /review/2026-12-16
    W->>Reg: sections()
    Reg-->>W: [chi tiêu, việc trong ngày, kế hoạch ngày mai, suy ngẫm]
    W-->>B: khung trang, mỗi mục là một thẻ hx-get, hx-trigger="load"
    par Các mục tải song song
        B->>E: GET /expenses/partials/daily-summary?date=2026-12-16
        E-->>B: HTML tổng chi
    and
        B->>T: GET /schedule/partials/daily-summary?date=2026-12-16
        T-->>B: HTML việc đã xong, chưa xong
    and
        B->>F: GET /reflection/partials/editor?date=2026-12-16
        F-->>B: form suy ngẫm
    end
    Note over B: Một mục lỗi thì HTMX chỉ thay mục đó bằng thông báo lỗi (REV-03)
```

Khi làm gợi ý AI (REF-07), thêm cho mỗi mục một hàm `ai_context` tùy chọn. Module `reflection` gọi các hàm đó
qua `core/daily_review` rồi ghép thành ngữ cảnh ("Hôm nay chi 320.000đ, xong 4/6 việc") mà không biết module
nào cung cấp.

> **Kiến thức: đảo ngược phụ thuộc (Dependency Inversion).** Thay vì trang tổng kết phụ thuộc vào ba
> module cụ thể, cả trang và các module cùng phụ thuộc vào một giao diện trừu tượng nằm ở tầng thấp hơn
> (`core`). Đây là chữ D trong SOLID, và cũng là ý tưởng đằng sau cơ chế plugin. Cách mỗi mục tự tải
> bằng HTMX là một dạng *composition ở tầng giao diện*, cùng tinh thần với micro-frontend.

### 6.4. Lưu suy ngẫm và xử lý xung đột (REF-02, REF-05)

```mermaid
sequenceDiagram
    participant B as Trình duyệt
    participant R as reflection/router.py
    participant S as reflection/service.py
    participant D as PostgreSQL

    loop Mỗi lần ngừng gõ 2 giây (hx-trigger="input delay:2s")
        B->>R: PUT /reflection/partials/editor?date=2026-12-16 (nội dung, version=3)
        R->>S: save_entry(session, user_id, date, data, version=3)
        S->>D: UPDATE ... WHERE ... AND version = 3
        alt Một dòng được cập nhật
            D-->>S: version = 4
            S-->>B: "Đã lưu lúc 23:41", version mới = 4
        else Không dòng nào (thiết bị khác đã lưu version 4)
            S-->>B: 409, hiện bản của bạn và bản mới nhất để chọn
        end
    end
```

Để không mất chữ khi mất mạng (REF-02), Alpine.js giữ bản nháp trong `localStorage` của trình duyệt và
xóa sau khi server xác nhận đã lưu.

### 6.5. Xem lịch tuần có sự kiện lặp (SCH-04, SCH-05)

1. Truy vấn các sự kiện có thể chạm vào tuần đang xem:
   sự kiện một lần nằm trong tuần, hoặc chuỗi lặp bắt đầu trước cuối tuần và
   `recurrence_ends_on` trống hoặc sau đầu tuần.
2. Với mỗi chuỗi lặp: đổi `starts_at` về giờ địa phương theo `timezone` của sự kiện, cho `rrule` sinh
   các lần lặp trong tuần theo giờ địa phương, rồi đổi từng lần về UTC. Làm theo giờ địa phương để
   "9h sáng" vẫn là 9h sáng sau khi đổi giờ mùa hè.
3. Lấy ngoại lệ của các chuỗi đó trong tuần, bỏ các lần bị hủy, thay giờ các lần bị dời.
   Lần đã dời được tìm theo ngày giờ mới, vì có thể dời từ tuần khác tới.
4. Gộp với sự kiện một lần, sắp theo giờ.

## 7. Danh sách route dự kiến

Route trả cả trang khi truy cập thường, trả partial khi có header `HX-Request`.

| Module | Route | Việc |
|---|---|---|
| core | `GET /login`, `POST /login`, `POST /logout` | Đăng nhập (#17) |
| core | `GET /signup`, `POST /signup` | Tự tạo tài khoản (CORE-07) |
| core | `GET`, `POST /signup/verify`, `POST /signup/resend` | Nhập mã xác minh email, gửi lại mã (CORE-15) |
| core | `GET /password`, `POST /password` | Đổi mật khẩu (CORE-09) |
| web | `GET`, `POST /forgot-password`, `GET`, `POST /forgot-password/reset` | Xin mã qua email rồi đặt mật khẩu mới (CORE-18) |
| web | `GET`, `POST /profile/email`, `POST /profile/email/code` | Xác minh email của tài khoản có từ trước (CORE-18) |
| web | `GET /profile`, `POST /profile` | Hồ sơ, lưu tên hiển thị và ảnh đại diện trong một lần, kể cả bỏ ảnh (CORE-11) |
| web | `POST /profile/appearance` | Lưu giao diện sáng tối, chủ đề riêng, chữ lớn, cảnh đứng yên (CORE-16) |
| web | `POST /profile/corner` | Lưu câu tự khắc và giờ bắt đầu ngày mới (CORE-17) |
| web | `GET /profile/avatar/{version}` | Xem ảnh đại diện của chính mình (CORE-11) |
| web | `GET /admin`, `POST /admin/signup` | Trang quản trị, bật tắt đăng ký, chỉ admin (CORE-08) |
| web | `GET`, `POST /admin/accounts/{user_id}/{operation}` | Đặt lại mật khẩu, khóa, mở khóa, xóa tài khoản (CORE-08) |
| web | `GET /export` | Tải file zip chứa dữ liệu của mình (CORE-04) |
| web | `GET /review`, `GET /review/{date}` | Trang tổng kết, mặc định ngày logic hôm nay |
| expenses | `GET /expenses?month=&category=&q=`, `POST /expenses` | Sổ theo tháng, theo danh mục hoặc kết quả tìm; ghi khoản chi từ một dòng |
| expenses | `POST /expenses/partials/quick-entry` | Xem trước dòng đang gõ |
| expenses | `GET /expenses/{id}/edit`, `PUT /expenses/{id}`, `DELETE /expenses/{id}`, `POST /expenses/restore` | Sửa, xóa, hoàn tác xóa |
| expenses | `GET /expenses/categories`, `POST /expenses/categories`, `PUT /expenses/categories/{id}`, `GET`, `POST /expenses/categories/{id}/delete` | Quản lý danh mục |
| expenses | `GET /expenses/partials/daily-summary?date=` | Mục trên trang tổng kết |
| feedback | `GET /feedback`, `POST /feedback` | Gửi góp ý, xem lại góp ý của mình (CORE-14) |
| feedback | `GET /admin/feedback`, `POST /admin/feedback/{feedback_id}/handled` | Đọc góp ý của mọi người, đánh dấu đã xử lý, chỉ admin (CORE-14) |
| feedback | `GET /feedback/partials/waiting-count` | Số góp ý đang chờ trên trang quản trị, chỉ admin |
| reflection | `GET /reflection`, `GET /reflection/{date}`, `POST /reflection/{date}` | Xem, lưu bài khi không có JavaScript; kèm bài của ngày này các năm trước (REF-04) |
| reflection | `GET /reflection/calendar?date=` | Lịch của tháng chứa ngày đó, mặc định tháng này (REF-04) |
| reflection | `GET`, `POST /reflection/search` | Tìm trong các bài cũ, gõ không dấu cũng được (REF-06) |
| reflection | `GET`, `PUT /reflection/partials/editor?date=` | Mục trên trang tổng kết; tự lưu khi đang gõ |
| schedule | `GET /schedule/tasks`, `POST /schedule/tasks`, `POST /schedule/tasks/{id}/edit` | Xem, thêm, sửa việc; `?edit={id}` mở form sửa tại dòng |
| schedule | `POST /schedule/tasks/{id}/status`, `POST /schedule/tasks/{id}/delete` | Xong, bỏ, làm lại, xóa hẳn |
| schedule | `POST /schedule/tasks/{id}/plan` | Chọn ngày làm (SCH-02, SCH-03) |
| schedule | `GET /schedule/calendar?day=` | Tuần chứa ngày đang chọn và chi tiết của ngày đó; `&edit={event_id}` mở form sửa (SCH-04) |
| schedule | `POST /schedule/events`, `POST /schedule/events/{event_id}/edit`, `POST /schedule/events/{event_id}/delete` | Thêm, sửa, xóa sự kiện; sự kiện lặp thì là cả chuỗi |
| schedule | `POST /schedule/events/{event_id}/occurrences/{original_date}/edit`, `.../cancel` | Sửa, bỏ riêng một lần lặp; mở form bằng `&edit={event_id}&on={original_date}` (SCH-05) |
| schedule | `GET /schedule/partials/daily-summary?date=`, `GET /schedule/partials/daily-events?date=`, `GET`, `POST /schedule/partials/plan-tomorrow` | Mục trên trang tổng kết |
| groups | `GET /groups`, `POST /groups`, `GET /groups/{group_id}` | Danh sách, tạo nhóm, trang của nhóm (GRP-01) |
| groups | `GET /groups/new`, `GET /groups/partials/people-for-new-group?person=&chosen=` | Tạo nhóm: đặt tên và chọn người trên một màn hình, bạn bè hiện sẵn (GRP-01) |
| groups | `GET /groups/{group_id}/search?words=&before=` | Tìm tin; giải mã rồi so trong Python, mỗi lần tối đa 5.000 tin (GRP-07) |
| groups | `GET /groups/{group_id}/photos?before=` | Ảnh đã gửi, mỗi trang 30 ảnh (GRP-07) |
| groups | `GET /groups/avatars/{user_id}/{version}` | Ảnh đại diện của bạn bè và người cùng cuộc trò chuyện, người khác nhận 404 (ADR-0038) |
| groups | `GET`, `POST /groups/friends`, `POST /groups/friends/{user_id}/accept`, `POST /groups/friends/{user_id}/remove` | Bạn bè và lời mời: xem và tìm, gửi, đồng ý, từ chối hoặc rút hoặc hủy (GRP-06) |
| groups | `POST /groups/friends/blocks`, `POST /groups/friends/{user_id}/unblock` | Chặn, bỏ chặn từ mục Bạn bè hoặc khi không có JavaScript (GRP-09) |
| groups | `POST /groups/{group_id}/partials/people/{user_id}/block`, `.../unblock` | Chặn, bỏ chặn ngay trong chat (GRP-09) |
| groups | `POST /groups/friends/partials/request` | Kết bạn ngay từ kết quả tìm người ở Chat (GRP-06, #218) |
| groups | `POST /groups/{group_id}/avatar`, `GET /groups/{group_id}/avatar/{version}` | Đặt hoặc gỡ ảnh nhóm, xem ảnh nhóm; chat riêng nhận 404 (GRP-01) |
| groups | `POST /groups/direct` | Mở chat riêng với một người (GRP-06) |
| groups | `POST /groups/{group_id}/members`, `POST /groups/{group_id}/members/{user_id}/remove` | Thêm người, mời ra hoặc tự rời |
| groups | `POST /groups/{group_id}/messages`, `POST /groups/{group_id}/messages/{message_id}/delete` | Gửi khi không có JavaScript, xóa tin (GRP-02) |
| groups | `POST /groups/{group_id}/partials/messages/{message_id}/edit` | Sửa tin của mình, trả các thay đổi như lúc gửi (ADR-0041) |
| groups | `POST /groups/{group_id}/partials/messages/{message_id}/delete` | Xóa một tin, trả ô thu hồi thay chỗ tin đó (GRP-02) |
| groups | `POST /groups/{group_id}/partials/messages/delete` | Xóa nhiều tin của mình một lần (GRP-02) |
| groups | `GET`, `POST /groups/{group_id}/partials/messages/{message_id}/forward` | Chọn nơi nhận, chuyển tiếp tin (ADR-0041) |
| groups | `GET`, `POST /groups/{group_id}/partials/changes`, `GET /groups/{group_id}/partials/older-messages?before=` | Tin mới sau số thứ tự `after` và người vừa xem thêm so với `seen`, gửi tại chỗ, tin cũ hơn |
| web | `POST /activity` | Trang báo đang có người dùng (ADR-0036) |
| web | `POST /profile/activity-status` | Hiện hoặc ẩn trạng thái hoạt động của mình |
| groups | `GET /groups/partials/presence` | Trạng thái hoạt động của bạn bè và người cùng trò chuyện, trang đang mở hỏi mỗi phút (ADR-0036) |
| groups | `GET /groups/{group_id}/images/{image_id}` | Ảnh của một tin (GRP-03) |
| groups | `POST /groups/{group_id}/messages/{message_id}/reactions`, `POST /groups/{group_id}/partials/messages/{message_id}/reactions` | Thả hoặc bỏ cảm xúc (GRP-04), không và có JavaScript |
| groups | `GET /groups/{group_id}/partials/messages/{message_id}/reaction-people` | Ai đã thả cảm xúc vào một tin (GRP-04) |
| groups | `GET /groups/{group_id}/partials/people/{user_id}`, `POST /groups/{group_id}/partials/people/{user_id}/friend` | Thẻ cá nhân trong chat, kết bạn từ thẻ (GRP-06) |
| groups | `GET`, `POST /groups/emoji`, `GET /groups/emoji/{emoji_id}`, `POST /groups/emoji/{emoji_id}/delete` | Danh sách, thêm, hình và xóa emoji trong kho chung |
| groups | `GET`, `POST /groups/{group_id}/expenses`, `GET /groups/{group_id}/expenses/new`, `GET /groups/{group_id}/expenses/{group_expense_id}`, `GET`, `POST /groups/{group_id}/expenses/{group_expense_id}/edit`, `POST /groups/{group_id}/expenses/{group_expense_id}/delete` | Ai nợ ai và mọi hóa đơn của nhóm, thêm, sửa, xóa (GRP-05). HTMX mở form thì chỉ nhận phần tờ giấy |
| groups | `GET`, `POST /groups/{group_id}/bank-account` | Thêm, đổi tài khoản nhận tiền của mình ngay từ chi tiêu nhóm (GRP-08) |
| groups | `POST /groups/{group_id}/expenses/{group_expense_id}/receipt` | Người nhận xác nhận số tiền thực nhận của một lần trả (GRP-05) |
| groups | `POST /groups/{group_id}/reminders` | Nhắc những người đang nợ mình, mỗi 24 giờ một lần (GRP-05) |
| groups | `GET /groups/{group_id}/debts/{user_id}`, `POST /groups/{group_id}/settlements` | Mình và một người nợ nhau những gì, đánh dấu đã trả đủ hoặc một phần (GRP-05) |

Dùng `PUT`, `DELETE` qua HTMX (`hx-put`, `hx-delete`) dù form HTML thuần chỉ có `GET`, `POST`: route
đúng ngữ nghĩa HTTP, và API dùng lại được nếu sau này có app mobile. Chưa có HTMX (#18) thì sửa và xóa là
`POST` tới đường dẫn có động từ, xem mục "Sửa tại chỗ" trong [architecture.md](architecture.md).

## 8. Lộ trình và kiến thức theo từng sprint

| Sprint | Làm gì | Kiến thức chính |
|---|---|---|
| 0 (đang làm) | Nền móng, #16 (mở rộng thành ngày logic), #17, tài liệu này | CI/CD, môi trường, migration, session, CSRF, múi giờ |
| 1 | Chi tiêu: EXP-01 đến EXP-04, danh mục mặc định, bộ test cô lập dữ liệu | Kiến trúc lớp, mẫu Money, ràng buộc database, migration có dữ liệu mẫu, HTMX partial, test service |
| 2 | Suy ngẫm REF-01 đến REF-03, việc cần làm SCH-01 đến SCH-03, trang tổng kết REV-01 đến REV-03 | Upsert, khóa lạc quan, đảo ngược phụ thuộc, composition giao diện, xử lý lỗi từng phần |
| 3 | Sự kiện và lặp lại SCH-04, SCH-05; EXP-05; REF-04, REF-05 | RFC 5545, múi giờ và DST, truy vấn tổng hợp (`GROUP BY`, window function), partial index |
| 4 | Xuất dữ liệu, tìm kiếm, AI (#22) | Full-text search, streaming response, giới hạn chi phí, bảo vệ dữ liệu khi gọi bên thứ ba |

Cuối Sprint 2 xét lại hạ tầng theo ADR-0003 bằng số đo thật (thời gian thức dậy, dung lượng, giờ chạy).

## 9. Tự kiểm tra

1. Vì sao `spent_on` là `date` mà `created_at` là `timestamptz`? Cho một ví dụ cụ thể nếu dùng nhầm.
2. Lúc 1h sáng ngày 17 giờ Việt Nam, server ở UTC. `date.today()` trên server trả ngày nào? Ngày logic
   là ngày nào?
3. Nếu chỉ kiểm tra `amount > 0` trong Pydantic, kể ra hai cách số âm vẫn vào được database.
4. Vì sao trả 404 chứ không trả 403 khi user A truy cập khoản chi của user B?
5. Viết câu `UPDATE` cho khóa lạc quan. Vì sao không được đọc `version` lên kiểm tra trong Python trước?
6. Cookie ký sẵn và session lưu trong database khác nhau thế nào khi bị mất điện thoại?
7. Một sự kiện lặp "9h sáng thứ Hai giờ New York". Vì sao phải sinh lần lặp theo giờ địa phương rồi
   mới đổi sang UTC?
8. Trang tổng kết cần dữ liệu ba module mà không import module nào. Giải thích cơ chế bằng lời của mình.
9. Với 1.000 user, nút thắt đầu tiên của hệ thống này là gì? Vì sao không phải CPU?

## 10. Đọc thêm

- Martin Kleppmann, *Designing Data-Intensive Applications*, chương 2 (mô hình dữ liệu) và chương 7
  (transaction, race condition). [dataintensive.net](https://dataintensive.net/)
- [Mô hình C4](https://c4model.com/) để vẽ kiến trúc theo tầng.
- [PostgreSQL: kiểu ngày giờ](https://www.postgresql.org/docs/current/datatype-datetime.html) và
  [Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html).
- [RFC 5545](https://datatracker.ietf.org/doc/html/rfc5545), mục 3.3.10 (RRULE).
- [OWASP Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).
- [HTMX: Hypermedia Systems](https://hypermedia.systems/), chương về partial và composition.
