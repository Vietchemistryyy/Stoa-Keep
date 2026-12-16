"""Cấu hình đọc từ biến môi trường hoặc file `.env`.

Mọi giá trị bí mật (key, mật khẩu) chỉ được đọc ở đây, không bao giờ viết thẳng vào code.
Xem `.env.example` để biết danh sách biến.
"""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="STOA_",
        extra="ignore",
    )

    app_name: str = "Stoa Keep"
    env: str = "development"  # development | production
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = 8000

    # SecretStr giấu giá trị khi in ra log: print(settings) chỉ hiện "**********"
    secret_key: SecretStr = SecretStr("dev-only-change-me")

    # Mặc định trỏ tới Postgres của `docker compose up db` trên máy local.
    database_url: str = "postgresql+psycopg://stoa_keep:stoa_keep@localhost:5432/stoa_keep"

    # Module AI. "disabled" = tắt, app vẫn chạy bình thường khi chưa có key.
    # Thêm nhà cung cấp mới: thêm tên vào Literal và đăng ký trong stoa_keep/ai/factory.py.
    ai_provider: Literal["disabled"] = "disabled"
    ai_model: str | None = None
    ai_api_key: SecretStr | None = None

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.is_production and settings.secret_key.get_secret_value() == "dev-only-change-me":
        raise RuntimeError("STOA_SECRET_KEY phải được đặt khi chạy production.")
    return settings
