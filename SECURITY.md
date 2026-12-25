# Bảo mật

## Báo lỗi bảo mật
Nếu bạn phát hiện lỗ hổng, vui lòng **không mở issue công khai**. Hãy dùng
[GitHub Private Vulnerability Reporting](https://github.com/Vietchemistryyy/Stoa-Keep/security/advisories/new).
App đưa cùng địa chỉ này ở `/.well-known/security.txt`; đổi nơi nhận thì sửa cả hai.

## Quy tắc giữ bí mật trong repo này
1. Mọi key, mật khẩu, token chỉ nằm trong file `.env` (đã bị `.gitignore`), không bao giờ viết vào code.
2. `.env.example` chỉ chứa giá trị mẫu. Thêm biến mới thì thêm vào cả hai file.
3. Code đọc cấu hình qua `src/stoa_keep/core/config.py`, dùng `SecretStr` cho giá trị bí mật để không bị in ra log.
4. `pre-commit` (gitleaks + detect-private-key + chặn `.env`) chạy trước mỗi commit, CI quét lại lần nữa trên GitHub.
5. Dữ liệu database nằm trong volume Docker hoặc server database, không bao giờ trong repo. File `*.db` và thư mục `data/` vẫn bị gitignore phòng khi dùng SQLite.
6. Image Docker không chứa `.env` hay key (xem `.dockerignore`); bí mật được truyền vào lúc chạy container.

## Nếu lỡ commit một key
Xóa commit không đủ, vì key vẫn nằm trong lịch sử git và có thể đã bị bot quét. Việc đầu tiên là
**thu hồi / đổi key đó ngay** ở nơi cấp key, sau đó mới dọn lịch sử git.
