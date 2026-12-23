"""Kết nối database qua SQLModel. Bảng được tạo bằng migration Alembic, không tạo ở đây."""

import asyncio
from collections.abc import AsyncIterator, Iterator
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import BigInteger, Column, DateTime, Identity, Integer, event, func
from sqlalchemy.engine import Engine, ExceptionContext
from sqlmodel import Field, Session, SQLModel, create_engine

from stoa_keep.core.clock import utc_now
from stoa_keep.core.config import get_settings

# Số request được dùng database cùng lúc, các request sau xếp hàng chờ. Mỗi request giữ tối đa hai
# kết nối: một của `get_session`, một lúc dựng trang để đọc chủ đề cảnh nền (web/scene.py).
MAX_DATABASE_REQUESTS = 10

# Khóa chính là bigint ở Postgres (ADR-0007). SQLite chỉ tự tăng với đúng kiểu INTEGER PRIMARY KEY,
# nên khi chạy test bằng SQLite thì dùng Integer (SQLite vẫn lưu được số 64 bit).
BigIntegerId = BigInteger().with_variant(Integer, "sqlite")


def id_field() -> Any:
    """Cột `id bigint generated always as identity primary key`.

    Là hàm chứ không phải hằng số vì mỗi bảng cần một đối tượng Column riêng.
    """
    return Field(
        default=None,
        sa_column=Column(BigIntegerId, Identity(always=True), primary_key=True),
    )


def user_id_field() -> Any:
    """Cột `user_id` của mọi bảng nghiệp vụ: bắt buộc, xóa user thì xóa luôn dữ liệu (ADR-0007)."""
    return Field(foreign_key="user.id", ondelete="CASCADE", nullable=False, sa_type=BigIntegerId)


class TimestampedModel(SQLModel):
    """Lớp cha thêm `created_at`, `updated_at` kiểu timestamptz (luôn kèm múi giờ, lưu UTC)."""

    created_at: datetime = Field(
        default_factory=utc_now,
        sa_type=DateTime(timezone=True),
        sa_column_kwargs={"server_default": func.now(), "nullable": False},
    )
    updated_at: datetime = Field(
        default_factory=utc_now,
        sa_type=DateTime(timezone=True),
        sa_column_kwargs={"server_default": func.now(), "nullable": False, "onupdate": utc_now},
    )


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    # SQLite mặc định KHÔNG kiểm tra khóa ngoại; bật lên để test giống Postgres (cascade, restrict)
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def _drop_row_values_from_error(context: ExceptionContext) -> None:
    """Bỏ phần DETAIL của lỗi Postgres vì nó chép lại cả dòng dữ liệu, gồm ghi chú (NFR-05).

    `hide_parameters` không che được phần này vì nó do Postgres viết ra.
    """
    for error in (context.original_exception, context.sqlalchemy_exception):
        if error is not None and error.args:
            error.args = (str(error.args[0]).partition("\nDETAIL:")[0], *error.args[1:])


@lru_cache
def get_engine() -> Engine:
    url = get_settings().database_url.get_secret_value()
    if url.startswith("sqlite:///"):
        # Tạo thư mục chứa file .db nếu chưa có
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    # hide_parameters: lỗi database ghi vào log không kèm giá trị của câu lệnh, ví dụ ghi chú
    engine = create_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=True,
        hide_parameters=True,
        # Đủ hai kết nối cho mỗi request, nếu không các request giữ kết nối thứ nhất sẽ chờ nhau mãi
        pool_size=MAX_DATABASE_REQUESTS,
        max_overflow=MAX_DATABASE_REQUESTS,
    )
    event.listen(engine, "handle_error", _drop_row_values_from_error)
    if url.startswith("sqlite"):
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    return engine


@lru_cache
def get_database_slots() -> asyncio.Semaphore:
    return asyncio.Semaphore(MAX_DATABASE_REQUESTS)


async def wait_for_database_slot() -> AsyncIterator[None]:
    """Chờ tới lượt mà không chiếm luồng nào, để request đang chạy luôn còn luồng để làm xong."""
    async with get_database_slots():
        yield


def get_session(_slot: Annotated[None, Depends(wait_for_database_slot)]) -> Iterator[Session]:
    """Dependency cho FastAPI: mỗi request một session."""
    with Session(get_engine()) as session:
        yield session
