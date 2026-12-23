# Runbook: dựng và vận hành server

Làm theo từng bước để dựng ba môi trường từ đầu, hoặc dựng lại khi mất. Lý do chọn Render và Neon ở
[ADR-0003](adr/0003-free-hosting-first-month.md), cách các bản đi qua từng môi trường ở
[ADR-0002](adr/0002-environments-and-deployment.md).

Repo này public. Chuỗi kết nối database, khóa và deploy hook chỉ dán vào Render, GitHub Secrets hoặc trình
quản lý mật khẩu; không dán vào issue, PR, file trong repo hay khung chat.

## Dựng lần đầu

### 1. Database trên Neon

1. Đăng ký ở [neon.com](https://neon.com) bằng tài khoản GitHub, chọn gói Free, không cần thẻ.
2. Tạo ba project `stoa-keep-develop`, `stoa-keep-staging`, `stoa-keep-production`. Mỗi project chọn
   **Postgres 17** và vùng **Singapore**.
3. Ở mỗi project bấm **Connect**, **tắt Connection pooling**, rồi chép chuỗi `postgresql://...`. App chỉ có
   một process nên không cần pooling, còn `pg_dump` thì không chạy được qua pooling.

### 2. App trên Render

Cần có sẵn image mang tag `develop`, `staging`, `production` trong
[kho image](https://github.com/vietchemistryyy/stoa-keep/pkgs/container/stoa-keep), và kho đó phải là public.

1. Đăng ký ở [render.com](https://render.com), không cần thẻ.
2. Mở [trang tạo ba service từ `render.yaml`](https://render.com/deploy?repo=https://github.com/vietchemistryyy/stoa-keep).
   Render hỏi `STOA_DATABASE_URL` của từng service: dán nguyên chuỗi của project Neon cùng tên. Mọi biến
   khác đã có sẵn trong file.
3. Đợi ba service báo **Live**, rồi mở `https://stoa-keep-develop.onrender.com/health`.

Nếu tên đã có người dùng, Render thêm đuôi vào địa chỉ và app trả lỗi 400. Khi đó sửa `STOA_ALLOWED_HOSTS`
trong `render.yaml` theo địa chỉ thật.

### 3. Nối GitHub với Render

1. Trong repo, mở [Settings > Environments](https://github.com/vietchemistryyy/stoa-keep/settings/environments),
   tạo ba environment `develop`, `staging`, `production`.
2. Ở mỗi environment thêm secret `RENDER_DEPLOY_HOOK_URL`. Giá trị lấy ở Render: service cùng tên >
   **Settings** > **Deploy Hook**. Ai có địa chỉ này thì deploy được, nên coi nó như mật khẩu.
3. Ở `staging` và `production` bật **Required reviewers** và chọn chính mình. Bỏ trống
   **Prevent self-review**, nếu không thì không ai approve được.
4. Mở [Settings > Actions > General](https://github.com/vietchemistryyy/stoa-keep/settings/actions), bật
   **Allow GitHub Actions to create and approve pull requests** để release-please mở được PR phát hành.
5. Mở [Settings > Variables](https://github.com/vietchemistryyy/stoa-keep/settings/variables/actions), thêm biến
   `DEPLOY_ENABLED` có giá trị `true`. Chưa có biến này thì mọi bước deploy và phát hành
   bị bỏ qua, nên làm bước này sau cùng.

### 4. Nơi lưu bản sao lưu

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

## Đưa bản mới lên

| Muốn | Làm | Kết quả |
|---|---|---|
| Lên `develop` | Merge PR vào `main` | Tự chạy khi CI xanh |
| Lên `staging` | Gắn tag rc (lệnh bên dưới) | Chờ bạn approve ở tab Actions |
| Lên `production` | Merge PR phát hành do release-please mở | Chờ bạn approve, rồi chạy đúng image của bản rc mới nhất |
| Vá gấp `production` | PR `fix/...` như thường, rồi merge PR phát hành | Bản `vX.Y.1` không cần rc |

Số phiên bản tiếp theo nằm ở tiêu đề PR phát hành. Ví dụ PR ghi `0.2.0` thì:

```bash
git fetch origin && git tag v0.2.0-rc.1 origin/main && git push origin v0.2.0-rc.1
```

Merge thêm code sau khi gắn rc thì gắn rc mới (`-rc.2`) và thử lại trên `staging` trước khi merge PR phát hành. Nếu
lỡ merge trước, bước deploy `production` dừng và báo có code chưa thử: gắn rc mới, rồi bấm **Re-run failed jobs**.

Workflow chỉ xanh khi `/health` trả đúng commit vừa deploy. Nếu đỏ thì GitHub gửi email, Render vẫn giữ bản cũ đang
chạy; lý do nằm ở **Logs** của service trên Render.

## Quay lại bản cũ

1. Mở [workflow Rollback](https://github.com/vietchemistryyy/stoa-keep/actions/workflows/rollback.yml), bấm
   **Run workflow**, chọn môi trường và nhập bản muốn quay lại, ví dụ `v0.2.0`. Các bản đã chạy ổn có tag trong
   [kho image](https://github.com/vietchemistryyy/stoa-keep/pkgs/container/stoa-keep); với `develop` thì nhập
   `sha-<commit>`.
2. Approve nếu là `staging` hoặc `production`.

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

## Sao lưu và khôi phục

Database `production` được sao lưu lúc khoảng 3 giờ sáng mỗi ngày (thư mục `daily/`) và ngay trước mỗi lần deploy
`production` (thư mục `before-deploy/`). Sao lưu lỗi thì không deploy. Bản cũ không tự xóa; nếu gần đầy 10 GB thì
đặt Lifecycle cho bucket.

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
5. Xóa file `.dump` khỏi máy. Thử trên `staging` thì đó là dữ liệu thật, nên xong thì nạp lại dữ liệu thử.

## Giới hạn của gói miễn phí

- App ngủ sau 15 phút không ai dùng; lần mở sau đó mất khoảng 1 phút.
- Ba service dùng chung 750 giờ chạy mỗi tháng. Hết giờ thì cả ba dừng tới đầu tháng sau.
- Neon cho mỗi project 1 GB dữ liệu, 5 GB truyền ra và 100 CU-giờ mỗi tháng, tức khoảng 400 giờ chạy ở mức nhỏ
  nhất (0,25 CU). Database tự ngủ sau 5 phút. Hết giờ hoặc hết lượng truyền ra thì database dừng tới tháng sau;
  đầy 1 GB thì không ghi thêm được. Cả ba trường hợp đều không mất dữ liệu.
