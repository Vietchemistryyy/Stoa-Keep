"""Cấu hình đọc từ biến môi trường hoặc file `.env`.

Mọi giá trị bí mật (key, mật khẩu) chỉ được đọc ở đây, không bao giờ viết thẳng vào code.
Xem `.env.example` để biết danh sách biến.
"""

from functools import lru_cache
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from cryptography.fernet import Fernet
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="STOA_",
        extra="ignore",
        # Lỗi cấu hình hiện trong log lúc khởi động, nên không kèm giá trị vì có thể là mật khẩu
        hide_input_in_errors=True,
    )

    app_name: str = "Stoa Keep"
    env: Literal["development", "develop", "staging", "production"] = "development"
    # Commit của image đang chạy, để deploy hỏi lại qua /health. Ghi sẵn vào image lúc build
    # (Dockerfile), không đặt bằng tay.
    revision: str = "local"
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = 8000

    # SecretStr giấu giá trị khi in ra log: print(settings) chỉ hiện "**********"
    secret_key: SecretStr = SecretStr("dev-only-change-me")

    # Mã hóa tin nhắn, ảnh trong chat (ADR-0031), nhật ký, chi tiêu và lịch (ADR-0050) trước khi
    # lưu. Chưa đặt thì lưu nguyên. Đã dùng thì không đổi được: mất khóa là không ai đọc lại được.
    message_encryption_key: SecretStr | None = None

    # Tên miền mà app chấp nhận, cách nhau bằng dấu phẩy; tên khác bị trả 400. Ngoài máy local thì
    # bắt buộc đặt tên miền cụ thể, vì "*" là chấp nhận mọi tên.
    allowed_hosts: Annotated[list[str], NoDecode] = ["*"]
    # IP hoặc dải IP của reverse proxy, cách nhau bằng dấu phẩy. Chỉ tin X-Forwarded-* từ những nơi
    # này; tin nhầm thì người lạ tự khai được IP để né giới hạn đăng nhập sai.
    forwarded_allow_ips: str = "127.0.0.1"

    # Bỏ không dùng quá số ngày này thì phải đăng nhập lại. Mỗi lần dùng app thì đếm lại từ đầu.
    session_days: int = Field(default=14, ge=1, le=365)

    # Cho khách tự tạo tài khoản ở /signup. Không đặt thì bật ở mọi môi trường trừ production, để
    # bản chạy công khai không mở cho người lạ khi chưa chủ động chọn.
    # Admin đã bật hoặc tắt trên trang quản trị thì theo lựa chọn đó (core/site_settings.py).
    signup_enabled: bool | None = None

    # Mặc định trỏ tới Postgres của `docker compose up db` trên máy local. Ngoài máy local thì bắt
    # buộc đặt.
    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://stoa_keep:stoa_keep@localhost:5432/stoa_keep"
    )

    # Múi giờ mặc định (tên IANA) và giờ cắt ngày logic (ADR-0006). Khi đã có bảng user, mỗi user
    # có giá trị riêng; hai biến này là giá trị mặc định cho user mới và cho trang chưa đăng nhập.
    timezone: str = "Asia/Ho_Chi_Minh"
    day_start_hour: int = Field(default=4, ge=0, le=23)

    # Module AI. "disabled" = tắt, app vẫn chạy bình thường khi chưa có key.
    # Thêm nhà cung cấp mới: thêm tên vào Literal và đăng ký trong stoa_keep/ai/factory.py.
    ai_provider: Literal["disabled"] = "disabled"
    ai_model: str | None = None
    ai_api_key: SecretStr | None = None

    # Gửi thư qua Brevo (ADR-0019). Chưa đặt cả hai thì app không gửi thư nào, và đăng ký không cần
    # xác minh email.
    email_api_key: SecretStr | None = None
    email_sender_address: str | None = None

    # Đăng nhập bằng Google (ADR-0033). Chưa đặt cả hai thì trang đăng nhập không hiện nút Google.
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None

    # Địa chỉ gửi lỗi về Sentry. App chưa gửi gì; có giá trị ở đây cũng chưa có tác dụng.
    sentry_dsn: SecretStr | None = None

    # Cờ tắt tính năng chưa ổn mà không cần deploy lại (ADR-0002) khai báo ở đây, tên bắt đầu bằng
    # `feature_`: trường `feature_weekly_report: bool = True` đọc từ `STOA_FEATURE_WEEKLY_REPORT`.

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def split_allowed_hosts(cls, value: str | list[str]) -> list[str]:
        names = value.split(",") if isinstance(value, str) else value
        return [name.strip() for name in names if name.strip()]

    @field_validator("message_encryption_key")
    @classmethod
    def message_encryption_key_must_be_usable(cls, value: SecretStr | None) -> SecretStr | None:
        """Khóa chép thiếu ký tự thì dừng ngay lúc khởi động, không đợi tới lúc có người gửi tin."""
        # `openssl rand -base64` viết + và /, còn Fernet chỉ nhận dạng dùng được trong URL
        key = value.get_secret_value().strip().replace("+", "-").replace("/", "_") if value else ""
        if not key:
            return None
        try:
            Fernet(key)
        except ValueError as error:
            raise ValueError(
                "STOA_MESSAGE_ENCRYPTION_KEY phải là 32 byte ngẫu nhiên viết dạng base64"
            ) from error
        return SecretStr(key)

    @field_validator("database_url")
    @classmethod
    def use_installed_postgres_driver(cls, value: SecretStr) -> SecretStr:
        """Neon đưa chuỗi `postgresql://...`, SQLAlchemy hiểu là psycopg2 mà app không cài.

        Đổi ở đây để dán nguyên chuỗi của họ là chạy được.
        """
        url = value.get_secret_value().strip()
        for scheme in ("postgresql://", "postgres://"):
            if url.startswith(scheme):
                url = f"postgresql+psycopg://{url.removeprefix(scheme)}"
        return SecretStr(url)

    @field_validator("timezone")
    @classmethod
    def timezone_must_be_iana_name(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as error:
            message = f"Múi giờ không hợp lệ (cần tên IANA như Asia/Ho_Chi_Minh): {value!r}"
            raise ValueError(message) from error
        return value

    @model_validator(mode="after")
    def email_settings_must_come_together(self) -> Self:
        """Thiếu một nửa mà vẫn chạy thì email giả lại đăng ký được mà không ai hay."""
        if bool(self.email_api_key) != bool(self.email_sender_address):
            raise ValueError("STOA_EMAIL_API_KEY và STOA_EMAIL_SENDER_ADDRESS phải đặt cùng nhau")
        return self

    @model_validator(mode="after")
    def google_settings_must_come_together(self) -> Self:
        if bool(self.google_client_id) != bool(self.google_client_secret):
            raise ValueError(
                "STOA_GOOGLE_CLIENT_ID và STOA_GOOGLE_CLIENT_SECRET phải đặt cùng nhau"
            )
        return self

    @property
    def allows_google_sign_in(self) -> bool:
        return bool(self.google_client_id)

    @property
    def sends_email(self) -> bool:
        return bool(self.email_api_key)

    @property
    def allows_signup(self) -> bool:
        """Khách có được tự tạo tài khoản không, sau khi áp giá trị mặc định theo môi trường."""
        return not self.is_production if self.signup_enabled is None else self.signup_enabled

    @property
    def is_local(self) -> bool:
        """Đang chạy trên máy của lập trình viên: dùng HTTP, không qua proxy."""
        return self.env == "development"

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_local:
        return settings
    # Giá trị rỗng, giá trị mặc định trong code và giá trị mẫu trong .env.example
    if settings.secret_key.get_secret_value() in {"", "dev-only-change-me", "change-me"}:
        raise RuntimeError("STOA_SECRET_KEY phải được đặt khi chạy trên server.")
    if "database_url" not in settings.model_fields_set or not settings.database_url:
        raise RuntimeError("STOA_DATABASE_URL phải được đặt khi chạy trên server.")
    if not settings.allowed_hosts or "*" in settings.allowed_hosts:
        raise RuntimeError("STOA_ALLOWED_HOSTS phải là tên miền cụ thể khi chạy trên server.")
    return settings
