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

### 3. Tài khoản đầu tiên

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

### 4. Kiểm tra IP

App khóa đăng nhập theo IP, nên phải thấy đúng IP của khách. Render không công bố dải IP nội bộ của họ;
dải trong `render.yaml` dựa trên cách các app khác quan sát được, nên phải thử lại trên server thật:

1. Mở app bằng điện thoại dùng 4G, rồi xem IP của điện thoại ở một trang như `https://ifconfig.me`.
2. Mở **Logs** của service trên Render, tìm dòng có `"logger": "uvicorn.access"` của lần mở đó.
3. IP đầu dòng phải là IP của điện thoại. Nếu là IP `10.x`, `172.64.x` hay một IP lạ thì chưa đúng: thêm dải
   chứa IP đó vào `STOA_FORWARDED_ALLOW_IPS`, chỉ khi nó thuộc Render hoặc Cloudflare. Không dùng `*`.

## Giới hạn của gói miễn phí

- App ngủ sau 15 phút không ai dùng; lần mở sau đó mất khoảng 1 phút.
- Ba service dùng chung 750 giờ chạy mỗi tháng. Hết giờ thì cả ba dừng tới đầu tháng sau.
- Neon cho mỗi project 1 GB dữ liệu và 100 giờ tính toán mỗi tháng.
