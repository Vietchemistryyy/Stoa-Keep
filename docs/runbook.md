# Runbook: dựng và vận hành server

Làm theo từng bước để dựng server từ đầu, hoặc dựng lại khi mất. Lý do chọn Render và Neon ở
[ADR-0003](adr/0003-free-hosting-first-month.md), cách bản mới lên server ở
[ADR-0013](adr/0013-staging-auto-deploy.md).

Hiện chỉ có một môi trường là `staging`, chạy ở <https://stoa-keep-trial.onrender.com>. `production` chưa
dựng và không workflow nào deploy lên đó; cách làm sẽ bàn riêng.

Repo này public. Chuỗi kết nối database, khóa và deploy hook chỉ dán vào Render, GitHub Secrets hoặc trình
quản lý mật khẩu; không dán vào issue, PR, file trong repo hay khung chat.

## Dựng lần đầu

### 1. Database trên Neon

1. Đăng ký ở [neon.com](https://neon.com) bằng tài khoản GitHub, chọn gói Free, không cần thẻ.
2. Tạo project `stoa-keep-staging`, chọn **Postgres 17** và vùng **Singapore**.
3. Bấm **Connect**, **tắt Connection pooling**, rồi chép chuỗi `postgresql://...`. App chỉ có
   một process nên không cần pooling, còn `pg_dump` thì không chạy được qua pooling.

### 2. App trên Render

Cần có sẵn image mang tag `staging` trong
[kho image](https://github.com/vietchemistryyy/stoa-keep/pkgs/container/stoa-keep), và kho đó phải là public.

1. Đăng ký ở [render.com](https://render.com), không cần thẻ.
2. Mở [trang tạo service từ `render.yaml`](https://render.com/deploy?repo=https://github.com/vietchemistryyy/stoa-keep).
   Render hỏi `STOA_DATABASE_URL`: dán nguyên chuỗi kết nối của Neon. Mọi biến khác đã có sẵn trong file.
3. Đợi service báo **Live**, rồi mở `https://stoa-keep-trial.onrender.com/health`.

Nếu tên đã có người dùng, Render thêm đuôi vào địa chỉ và app trả lỗi 400. Khi đó sửa `STOA_ALLOWED_HOSTS`
trong `render.yaml` theo địa chỉ thật.

### 3. Nối GitHub với Render

1. Trên Render, mở service `stoa-keep-trial` > **Settings**. **Image URL** phải là
   `ghcr.io/vietchemistryyy/stoa-keep:staging`. Nếu đang là một tag `sha-...` thì đổi lại, nếu không thì mỗi lần
   sửa biến môi trường app quay về bản cũ đó.
2. Cũng ở trang đó, chép địa chỉ **Deploy Hook**. Ai có địa chỉ này thì deploy được, nên coi nó như mật khẩu.
3. Trong repo, mở [Settings > Environments](https://github.com/vietchemistryyy/stoa-keep/settings/environments),
   tạo environment `staging`, để trống **Required reviewers**, rồi thêm vào đó **Environment secret** tên
   `RENDER_DEPLOY_HOOK_URL` với địa chỉ vừa chép.
4. Mở [Settings > Variables](https://github.com/vietchemistryyy/stoa-keep/settings/variables/actions), thêm
   **Repository variable** tên `STAGING_URL`, giá trị `https://stoa-keep-trial.onrender.com`. Chưa có biến này
   thì bước deploy bị bỏ qua, nên làm sau cùng. Muốn tạm dừng tự deploy thì xóa biến này.

### 4. Nơi lưu bản sao lưu

Chỉ làm khi có `production`; database `staging` không được sao lưu.

Dùng Backblaze B2: 10 GB miễn phí. Nơi khác tương thích S3 cũng được, chỉ đổi các giá trị ở bước 3.

1. Đăng ký ở [backblaze.com](https://www.backblaze.com/sign-up/cloud-storage-v2), tạo bucket ở chế độ **Private** và
   bật mã hóa mặc định. Ghi lại **Endpoint** hiện cạnh tên bucket.
2. Ở **Application Keys** tạo một khóa chỉ dùng cho bucket đó. Khóa chỉ hiện một lần.
3. Trong repo, mở [Settings > Secrets and variables > Actions](https://github.com/vietchemistryyy/stoa-keep/settings/secrets/actions)
   và thêm:

| Loại | Tên | Giá trị |
|---|---|---|
| Secret | `PRODUCTION_DATABASE_URL` | Chuỗi kết nối Neon của `stoa-keep-production` |
| Secret | `BACKUP_ACCESS_KEY_ID` | `keyID` của khóa B2 |
| Secret | `BACKUP_SECRET_ACCESS_KEY` | `applicationKey` của khóa B2 |
| Variable | `BACKUP_BUCKET` | Tên bucket |
| Variable | `BACKUP_ENDPOINT` | `https://` cộng với Endpoint của bucket |

4. Mở [workflow Backup](https://github.com/vietchemistryyy/stoa-keep/actions/workflows/backup.yml), bấm
   **Run workflow**. Phải xanh và trong bucket có file ở thư mục `daily/`.

### 5. Tài khoản đầu tiên

Đăng ký tự do đang tắt, nên tạo tài khoản từ máy mình, trong thư mục repo. Lệnh đầu hỏi chuỗi kết nối của môi
trường cần tạo và không hiện khi dán:

```bash
read -rsp "Chuỗi kết nối: " STOA_DATABASE_URL && export STOA_DATABASE_URL
uv run stoa-keep create-user
uv run stoa-keep grant-admin
unset STOA_DATABASE_URL
```

Đặt mật khẩu mới và mạnh. Không chép database trên máy mình lên server: trong đó có tài khoản thử với mật khẩu
yếu. Nếu có lúc phải chép thì xóa tài khoản đó trước, rồi mới xuất dữ liệu.

### 6. Kiểm tra IP

App khóa đăng nhập theo IP, nên phải thấy đúng IP của khách. Render không công bố dải IP nội bộ của họ;
dải trong `render.yaml` dựa trên cách các app khác quan sát được, nên phải thử lại trên server thật:

1. Mở app bằng điện thoại dùng 4G, rồi xem IP của điện thoại ở một trang như `https://ifconfig.me`.
2. Mở **Logs** của service trên Render, tìm dòng có `"logger": "uvicorn.access"` của lần mở đó.
3. IP đầu dòng phải là IP của điện thoại. Nếu là IP `10.x`, `172.64.x` hay một IP lạ thì chưa đúng: thêm dải
   chứa IP đó vào `STOA_FORWARDED_ALLOW_IPS`, chỉ khi nó thuộc Render hoặc Cloudflare. Không dùng `*`.

### 7. Gửi thư qua Brevo

Chưa làm mục này thì app không gửi thư nào và ai cũng đăng ký được bằng email không có thật (ADR-0019).

1. Đăng ký gói miễn phí ở [brevo.com](https://www.brevo.com).
2. Vào **Settings > Senders, Domains, IPs > Senders**, bấm **Add a sender**, điền tên `Stoa Keep` và địa chỉ
   email dùng để gửi. Brevo gửi mã 6 số tới địa chỉ đó để xác nhận.
3. Trong Settings, mở trang API key và tạo một khóa mới. Khóa chỉ hiện một lần. Chọn khóa giới hạn quyền
   (**Restricted**) thì đặt **Transactional email** là **All**: mức **Read** chỉ xem được, không gửi được thư
   ([bảng quyền](https://help.brevo.com/hc/en-us/articles/40158277171474-About-API-key-permissions)).
4. Vào **Settings > Security > Authorized IPs**, dòng **API keys**: nếu đang **Activated** thì bấm **Deactivate
   for API**. IP của Render Free thay đổi được, mà Brevo tự bật chặn IP lạ sau 30 ngày không thấy IP mới. Nên xem
   lại mục này sau khoảng một tháng.
5. Trên Render, mở service > **Environment**, thêm **cả hai** biến trong một lần lưu: `STOA_EMAIL_API_KEY` là khóa
   vừa tạo, `STOA_EMAIL_SENDER_ADDRESS` là địa chỉ ở bước 2. Thiếu một trong hai thì app không khởi động.
6. Đăng ký thử bằng một email khác của mình. Phải nhận được mã, rồi nhận thư chào mừng; xem cả mục Thư rác.

Không gửi được thư thì tìm `Brevo` trong **Logs** của service. Dòng đó kèm lý do của Brevo.
Mã 401 là khóa sai hoặc IP bị chặn, mã 403 thường là khóa thiếu quyền ở bước 3.

### 8. Đăng nhập bằng Google

Chưa làm mục này thì trang đăng nhập không hiện nút Google (ADR-0033).

1. Mở [Google Auth Platform](https://console.cloud.google.com/auth/overview), tạo project, bấm **Get started**, điền
   tên app và email. Ở **Audience** chọn **External**. Không chọn Personal: chỉ một tài khoản vào được, và không
   đổi lại được.
2. Mở [Clients](https://console.cloud.google.com/auth/clients), tạo client loại web application. Thêm vào
   **Authorized redirect URIs** địa chỉ của từng môi trường, khớp từng ký tự:
   - `https://stoa-keep-trial.onrender.com/login/google/callback`
   - `http://127.0.0.1:8000/login/google/callback` nếu muốn thử trên máy mình
3. Chép **Client ID** và **Client secret**. Secret chỉ hiện một lần.
4. Trên Render, mở service > **Environment**, thêm **cả hai** biến trong một lần lưu: `STOA_GOOGLE_CLIENT_ID` và
   `STOA_GOOGLE_CLIENT_SECRET`. Thiếu một trong hai thì app không khởi động.
5. Mở [Branding](https://console.cloud.google.com/auth/branding), điền rồi lưu. Thiếu các link này thì nút
   **Publish app** bị xám:
   - Application home page: `https://stoa-keep-trial.onrender.com/`
   - Application privacy policy link: `https://stoa-keep-trial.onrender.com/privacy`
   - Application terms of service link: `https://stoa-keep-trial.onrender.com/terms`
   - Authorized domains: `stoa-keep-trial.onrender.com`

   Rồi ở [Audience](https://console.cloud.google.com/auth/audience), bấm **Publish app**.
6. Mở trang đăng nhập, bấm **Tiếp tục với Google** và vào thử.

Google báo `redirect_uri_mismatch` là địa chỉ ở bước 2 chưa khớp; sửa xong có thể phải chờ từ 5 phút tới vài giờ.
App báo Google chưa xác nhận được thì tìm `Google` trong **Logs** của service; mã 401 thường là secret sai.

### 9. Mã hóa tin nhắn

Khóa này mã hóa tin nhắn, ảnh trong chat (ADR-0031), nhật ký, ghi chú chi tiêu, việc cần làm và lịch (ADR-0050). Chưa
làm mục này thì chúng nằm dạng chữ thường trong database. **Mất khóa là mất mọi thứ đã mã hóa**, không ai lấy lại được, nên phải cất bản sao trước rồi mới dùng.

1. Bản app có tính năng này phải đang chạy: đợi deploy xong rồi mới thêm khóa.
2. Tạo khóa trên máy mình: `openssl rand -base64 32`. Khóa là dòng 44 ký tự, kết thúc bằng dấu `=`.
3. Lưu khóa vào trình quản lý mật khẩu, đặt tên "Stoa Keep, khóa mã hóa tin nhắn". Mở lại mục vừa lưu và so với dòng
   trên màn hình. Không cất chung chỗ với bản sao lưu database, không gửi qua chat hay email.
4. Trên Render, mở service > **Environment**, thêm `STOA_MESSAGE_ENCRYPTION_KEY` bằng cách chép **từ trình quản lý mật
   khẩu**, rồi lưu. App tự khởi động lại và mã hóa cả tin cũ. Trong khoảng một phút chuyển bản, có thể thấy câu
   "[Không giải mã được nội dung này]"; tải lại trang là hết.
5. Trong **Logs**, tìm dòng `Đã mã hóa ... tin nhắn và ảnh cũ`. Mở app xem một tin cũ và gửi một tin mới.
   Trang `/privacy` chỉ nói tin nhắn được mã hóa khi app đang có khóa, nên xem ở đó cũng biết.

Sau đó không đổi hay xóa biến này. Lỡ đổi thì đặt lại đúng khóa cũ: tin đọc được lại, chỉ mất những tin gửi trong lúc
dùng khóa khác. App báo `STOA_MESSAGE_ENCRYPTION_KEY phải là 32 byte` và không khởi động là do khóa chép thiếu.

## Đưa bản mới lên

Merge PR vào `main`. Khi CI trên `main` xanh, job `deploy-staging` tự đưa đúng bản đó lên `staging`. Không có bước
nào khác, và không có gì lên `production`.

Code sau khi merge giống hệt code PR đã test xanh thì CI bỏ qua job `test`, bản mới lên nhanh hơn nhiều. Muốn được vậy
thì bấm **Update branch** ở PR và đợi CI xanh trước khi merge. Khác dù một file, hoặc PR test xong đã quá 14 ngày, thì
CI chạy lại đủ test.

Workflow chỉ xanh khi `/health?revision=<commit>` xác nhận app đang chạy đúng commit vừa deploy. Nếu đỏ thì GitHub
gửi email, Render vẫn giữ bản cũ đang chạy; lý do nằm ở **Logs** của service trên Render.

Merge liên tiếp vài PR thì các lần deploy chạy lần lượt. Hai PR merge sát nhau có thể xong ngược thứ tự: mở
`/health?revision=<commit mới nhất của main, đủ 40 ký tự>`, nếu `is_running_revision` là `false` thì chạy workflow
Rollback với commit đó.

## Quay lại bản cũ

1. Mở [workflow Rollback](https://github.com/vietchemistryyy/stoa-keep/actions/workflows/rollback.yml), bấm
   **Run workflow** và nhập `sha-<commit>` của bản muốn quay lại, đủ 40 ký tự. Các bản có trong
   [kho image](https://github.com/vietchemistryyy/stoa-keep/pkgs/container/stoa-keep).
2. Lần merge kế tiếp lại đưa bản mới nhất lên, nên sửa lỗi hoặc revert trên `main` trước khi merge tiếp.

Rollback chỉ đổi code, không đụng dữ liệu. Image cũ gặp database mới hơn thì bỏ qua bước migration và chạy tiếp, vì
migration viết theo kiểu expand/contract. Nếu chính migration gây lỗi thì lùi nó từ máy mình, bằng code của bản
**mới** (bản cũ không có file migration đó):

```bash
read -rsp "Chuỗi kết nối: " STOA_DATABASE_URL && export STOA_DATABASE_URL
uv run alembic downgrade -1
unset STOA_DATABASE_URL
```

Lùi migration thì xóa luôn dữ liệu của bảng, cột mà nó thêm (ví dụ `0013` xóa hết ảnh đại diện), nên sao lưu trước.
Làm rollback code trước rồi mới lùi migration: bản mới mà khởi động lại thì nó chạy lại migration đó.

Quay lại bản trước ADR-0031 (tin nhắn) hoặc ADR-0050 (nhật ký, chi tiêu, lịch) khi đã bật mã hóa thì nội dung hiện thành
chuỗi `encrypted:v1:...`. Đừng sửa các ô đó. Nội dung không mất, đưa bản mới lên lại là đọc được.

Lùi migration `0046` hoặc `0050` thì đặt thêm `STOA_MESSAGE_ENCRYPTION_KEY` đúng như trên Render trước khi chạy lệnh, để trả dữ liệu về
chữ thường. Thiếu khóa thì lệnh dừng và không đổi gì.

## Sao lưu và khôi phục

Khi đã làm mục 4 ở trên, database `production` được sao lưu lúc khoảng 3 giờ sáng mỗi ngày (thư mục `daily/`). Bản cũ
không tự xóa; nếu gần đầy 10 GB thì đặt Lifecycle cho bucket. `staging` chỉ có lịch sử 6 giờ của Neon Free.

GitHub tự tắt workflow chạy theo lịch khi repo public không có hoạt động nào trong 60 ngày, nên nếu nghỉ lâu thì
kiểm tra tab Actions.

Khôi phục, thử trên `staging` mỗi sprint một lần:

1. Nếu khôi phục lên `production`: chạy workflow Backup trước để giữ lại trạng thái hiện tại, rồi bấm **Suspend**
   service trên Render để không ai ghi thêm.
2. Tải file `.dump` cần dùng từ trang web của B2.
3. Chạy lệnh dưới, với chuỗi kết nối của môi trường **nhận** dữ liệu. Lệnh **xóa sạch** database đó rồi mới nạp:

```bash
read -rsp "Chuỗi kết nối: " RESTORE_URL && export RESTORE_URL
docker run --rm --interactive --env RESTORE_URL postgres:17 sh -c '
  psql "$RESTORE_URL" --quiet --command "DROP SCHEMA public CASCADE; CREATE SCHEMA public" &&
  pg_restore --no-owner --no-acl --exit-on-error --dbname="$RESTORE_URL"' < ten-file.dump
unset RESTORE_URL
```

4. Khởi động lại service trên Render (**Resume**, hoặc **Manual Deploy**) để app chạy các migration còn thiếu, rồi
   đăng nhập và xem khoản chi gần nhất.
   Tin nhắn, nhật ký, ghi chú và lịch trong bản sao lưu chỉ đọc được khi service có đúng `STOA_MESSAGE_ENCRYPTION_KEY` của lúc sao lưu.
5. Xóa file `.dump` khỏi máy. Thử trên `staging` thì đó là dữ liệu thật, nên xong thì nạp lại dữ liệu thử.

## Giới hạn của gói miễn phí

- Brevo gửi 300 thư mỗi ngày, mỗi người đăng ký mới dùng ít nhất hai thư. Hết lượt thì trang đăng ký báo chưa gửi
  được thư. Trang quên mật khẩu thì không báo, để không lộ email nào có tài khoản; xem `Brevo` trong **Logs**.
- App ngủ sau 15 phút không ai dùng; lần mở sau đó mất khoảng 1 phút.
- Các service trong cùng workspace dùng chung 750 giờ chạy mỗi tháng. Hết giờ thì tất cả dừng tới đầu tháng sau.
- Neon cho mỗi project 1 GB dữ liệu, 5 GB truyền ra và 100 CU-giờ mỗi tháng, tức khoảng 400 giờ chạy ở mức nhỏ
  nhất (0,25 CU). Database tự ngủ sau 5 phút. Hết giờ hoặc hết lượng truyền ra thì database dừng tới tháng sau;
  đầy 1 GB thì không ghi thêm được. Cả ba trường hợp đều không mất dữ liệu.
