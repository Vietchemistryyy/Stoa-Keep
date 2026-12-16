import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from stoa_keep.core.config import get_settings
from stoa_keep.core.db import get_engine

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
    monkeypatch.setenv("STOA_AI_PROVIDER", "disabled")
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield
    get_settings.cache_clear()
    get_engine.cache_clear()


@pytest.fixture
def alembic_config() -> Config:
    return Config(REPO_ROOT / "alembic.ini")


@pytest.fixture
def client(alembic_config):
    command.upgrade(alembic_config, "head")
    from stoa_keep.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client
