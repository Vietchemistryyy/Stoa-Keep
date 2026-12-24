"""Chặn thử liên tục ở trang đăng ký, trang quên mật khẩu và các form hỏi lại mật khẩu: quá
`MAX_FAILURES` lần trong `WINDOW` thì tạm khóa. Trang đăng nhập có bộ đếm riêng trong database, xem
`core/login_attempts.py`.

Lưu trong bộ nhớ của process. Đủ cho app một process (system design mục 2.2); khởi động lại thì bộ
đếm về 0, chấp nhận được. Khi chạy nhiều process thì phải chuyển bộ đếm vào database hoặc Redis.
"""

from collections import defaultdict, deque
from datetime import datetime, timedelta
from threading import Lock

from stoa_keep.core.clock import utc_now

MAX_FAILURES = 5
WINDOW = timedelta(minutes=15)


class LoginThrottle:
    def __init__(self, max_failures: int = MAX_FAILURES, window: timedelta = WINDOW) -> None:
        self.max_failures = max_failures
        self.window = window
        self._failures: dict[str, deque[datetime]] = defaultdict(deque)
        self._lock = Lock()

    def _forget_old_failures(self, client_key: str, now: datetime) -> deque[datetime]:
        failures = self._failures[client_key]
        while failures and now - failures[0] >= self.window:
            failures.popleft()
        return failures

    def is_locked(self, client_key: str, now: datetime | None = None) -> bool:
        with self._lock:
            failures = self._forget_old_failures(client_key, now or utc_now())
            return len(failures) >= self.max_failures

    def record_failure(self, client_key: str, now: datetime | None = None) -> None:
        with self._lock:
            now = now or utc_now()
            self._forget_old_failures(client_key, now).append(now)

    def reset(self, client_key: str) -> None:
        """Gõ đúng thì xóa bộ đếm."""
        with self._lock:
            self._failures.pop(client_key, None)

    def clear(self) -> None:
        """Chỉ dùng trong test."""
        with self._lock:
            self._failures.clear()


# Đếm mọi lần gửi form đăng ký, kể cả thành công: chặn tạo tài khoản hàng loạt và dò email đã có.
signup_throttle = LoginThrottle(max_failures=10)

# Đếm lần nhập sai khi đã đăng nhập mà phải gõ lại mật khẩu (đổi mật khẩu, thao tác của admin), theo
# id của user: người mượn được phiên đang mở cũng không dò được mật khẩu.
password_check_throttle = LoginThrottle()

# Trang quên mật khẩu. Mỗi email nhận tối đa 5 thư mỗi giờ, để không ai làm đầy hộp thư người khác.
# Nhập mã chỉ đếm theo IP: mã dài nên dò không ra, còn đếm theo email thì người lạ chặn được chủ tài
# khoản.
code_request_throttle = LoginThrottle(max_failures=10)
code_email_throttle = LoginThrottle(window=timedelta(hours=1))
code_entry_throttle = LoginThrottle(max_failures=10)
