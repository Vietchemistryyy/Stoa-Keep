"""Giới hạn số lần tìm người mà không ra ai, để không dò được email từng chữ một (ADR-0046).

Gõ đúng email thì chữ nào cũng ra kết quả, còn người dò phải thử sai hàng chục lần cho mỗi chữ. Nằm
trong database nên không mất khi app ngủ hoặc khởi động lại.
"""

import hmac
from datetime import datetime, timedelta

from sqlalchemy import DateTime, Index, LargeBinary
from sqlmodel import Field, Session, SQLModel, col, delete, func, select

from stoa_keep.core.clock import utc_now
from stoa_keep.core.config import get_settings
from stoa_keep.core.db import id_field, user_id_field


class PeopleSearchMiss(SQLModel, table=True):
    """Một lần tìm không ra ai. Chỉ lưu HMAC, không lưu chữ người ta gõ."""

    __tablename__ = "people_search_miss"
    __table_args__ = (
        Index("people_search_miss_user_id_created_at_idx", "user_id", "created_at"),
        Index("people_search_miss_created_at_idx", "created_at"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    query_hash: bytes = Field(sa_type=LargeBinary(32), nullable=False)
    created_at: datetime = Field(sa_type=DateTime(timezone=True), nullable=False)


def _hash_query(user_id: int, query: str) -> bytes:
    secret_key = get_settings().secret_key.get_secret_value()
    return hmac.digest(secret_key.encode(), f"people-search:{user_id}:{query}".encode(), "sha256")


def _day_before(now: datetime | None) -> datetime:
    return (now or utc_now()) - timedelta(days=1)


def is_email_search_paused(session: Session, user_id: int, now: datetime | None = None) -> bool:
    """Đã tìm hụt 30 lần trong 24 giờ thì chỉ còn tìm được theo tên."""
    miss_count = session.exec(
        select(func.count()).where(
            PeopleSearchMiss.user_id == user_id,
            col(PeopleSearchMiss.created_at) > _day_before(now),
        )
    ).one()
    return miss_count >= 30


def record_search_miss(
    session: Session, user_id: int, query: str, now: datetime | None = None
) -> None:
    """`query` đã bỏ khoảng trắng hai đầu và viết thường.

    Gõ tiếp một chữ đã hụt thì chắc chắn vẫn hụt và không cho biết thêm gì, nên không tính. Nhờ vậy
    gõ cả một email chưa có tài khoản chỉ tốn một lần, dù ô tìm hỏi lại sau mỗi chữ.
    """
    beginnings = [_hash_query(user_id, query[:length]) for length in range(1, len(query) + 1)]
    already_missed = session.exec(
        select(PeopleSearchMiss.id).where(
            PeopleSearchMiss.user_id == user_id,
            col(PeopleSearchMiss.query_hash).in_(beginnings),
            col(PeopleSearchMiss.created_at) > _day_before(now),
        )
    ).first()
    if already_missed is not None:
        return
    session.exec(
        delete(PeopleSearchMiss)
        .where(col(PeopleSearchMiss.created_at) <= _day_before(now))
        # Để database tự so giờ: SQLite trả giờ không kèm múi giờ nên Python không so được
        .execution_options(synchronize_session=False)
    )
    session.add(
        PeopleSearchMiss(
            user_id=user_id, query_hash=_hash_query(user_id, query), created_at=now or utc_now()
        )
    )
    # Không ai có thông báo mới, nên các trang đang mở không phải hỏi lại chuông (ADR-0035)
    session.info["keeps_change_marker"] = True
    session.commit()
