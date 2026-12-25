import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import MetaData
from sqlmodel import Session

from stoa_keep.core.config import get_settings
from stoa_keep.core.db import get_database_slots, get_engine

REPO_ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="session")
def database_url(tmp_path_factory) -> str:
    """Postgres thật nếu có STOA_TEST_DATABASE_URL (CI), không thì SQLite tạm."""
    return (
        os.environ.get("STOA_TEST_DATABASE_URL")
        or f"sqlite:///{tmp_path_factory.mktemp('database')}/test.db"
    )


@pytest.fixture(autouse=True)
def test_settings(database_url, monkeypatch):
    # Test không bao giờ đụng vào database hay cấu hình thật trong .env
    monkeypatch.setenv("STOA_DATABASE_URL", database_url)
    monkeypatch.setenv("STOA_SIGNUP_ENABLED", "true")
    monkeypatch.setenv("STOA_AI_PROVIDER", "disabled")
    monkeypatch.setenv("STOA_EMAIL_API_KEY", "")
    monkeypatch.setenv("STOA_EMAIL_SENDER_ADDRESS", "")
    # Mọi test chạy với tin nhắn được mã hóa, như trên server
    monkeypatch.setenv("STOA_MESSAGE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("STOA_GOOGLE_CLIENT_ID", "")
    monkeypatch.setenv("STOA_GOOGLE_CLIENT_SECRET", "")
    monkeypatch.setenv("STOA_TIMEZONE", "Asia/Ho_Chi_Minh")
    monkeypatch.setenv("STOA_DAY_START_HOUR", "4")
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_database_slots.cache_clear()
    yield
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_database_slots.cache_clear()


@pytest.fixture
def alembic_config() -> Config:
    return Config(REPO_ROOT / "alembic.ini")


@pytest.fixture
def migrated_database(alembic_config):
    """Database đã chạy hết migration. Sau mỗi test xóa sạch dữ liệu để các test không dính nhau."""
    command.upgrade(alembic_config, "head")
    yield get_engine()
    engine = get_engine()
    metadata = MetaData()
    metadata.reflect(engine)
    with engine.begin() as connection:
        for table in reversed(metadata.sorted_tables):
            if table.name != "alembic_version":
                connection.execute(table.delete())


@pytest.fixture
def db_session(migrated_database):
    with Session(migrated_database) as session:
        yield session


@pytest.fixture
def password() -> str:
    """Mật khẩu mẫu đủ dài cho mọi user tạo trong test."""
    return "correct-horse-battery"


@pytest.fixture
def make_user(db_session, password):
    """Tạo user nhanh trong test: `make_user("a@example.com")`."""
    from stoa_keep.core.users import create_user
    from stoa_keep.main import register_module_hooks

    register_module_hooks()  # để user mới có dữ liệu mặc định như khi tạo qua app

    def _make_user(email: str = "viet@example.com", **options):
        return create_user(db_session, email, password, **options)

    return _make_user


@pytest.fixture
def client(migrated_database):
    from stoa_keep.core import login_throttle
    from stoa_keep.main import create_app
    from stoa_keep.modules.groups import friend_router

    throttles = [
        login_throttle.signup_throttle,
        login_throttle.password_check_throttle,
        login_throttle.code_request_throttle,
        login_throttle.code_email_throttle,
        login_throttle.code_entry_throttle,
        friend_router.friend_request_push_throttle,
    ]
    for throttle in throttles:
        throttle.clear()
    # Mọi request POST cần token CSRF: cookie và header khớp nhau như trình duyệt thật gửi
    token = "csrf-token-for-tests"
    with TestClient(
        create_app(), cookies={"stoa_csrf": token}, headers={"X-CSRF-Token": token}
    ) as test_client:
        yield test_client
    for throttle in throttles:
        throttle.clear()


def _log_in(test_client: TestClient, email: str, password: str) -> None:
    response = test_client.post(
        "/login", data={"email": email, "password": password}, follow_redirects=False
    )
    assert response.status_code == 303, response.text


@pytest.fixture
def log_in():
    """Hàm đăng nhập cho test: `log_in(client, email, password)`."""
    return _log_in


@pytest.fixture
def logged_in_client(client, make_user, password):
    """Client đã đăng nhập bằng user `viet@example.com`; user nằm ở `client.user`."""
    user = make_user("viet@example.com")
    _log_in(client, user.email, password)
    client.user = user
    return client
