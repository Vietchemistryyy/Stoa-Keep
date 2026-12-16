"""Kết nối database qua SQLModel. Bảng được tạo bằng migration Alembic, không tạo ở đây."""

from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path

from sqlalchemy.engine import Engine
from sqlmodel import Session, create_engine

from stoa_keep.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    url = get_settings().database_url
    if url.startswith("sqlite:///"):
        # Tạo thư mục chứa file .db nếu chưa có
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args, pool_pre_ping=True)


def get_session() -> Iterator[Session]:
    """Dependency cho FastAPI: mỗi request một session."""
    with Session(get_engine()) as session:
        yield session
