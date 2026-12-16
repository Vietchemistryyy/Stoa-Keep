import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Test dùng DB tạm, không đụng vào data thật
    monkeypatch.setenv("STOA_DATABASE_URL", f"sqlite:///{tmp_path}/test.db")
    from stoa_keep.core.config import get_settings
    from stoa_keep.core.db import get_engine

    get_settings.cache_clear()
    get_engine.cache_clear()
    from stoa_keep.main import create_app

    with TestClient(create_app()) as c:
        yield c
