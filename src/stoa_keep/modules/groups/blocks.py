"""Đọc xem ai đã chặn ai (ADR-0051). Chặn và bỏ chặn nằm ở `friends.py`.

Tách riêng để `service.py` dùng được mà không import vòng.
"""

from typing import Literal

from sqlmodel import Session, col, or_, select

from stoa_keep.modules.groups.models import UserBlock

type BlockStatus = Literal["none", "by_me", "by_them"]


def block_status(session: Session, user_id: int, pair_key: str) -> BlockStatus:
    """Hai người chặn lẫn nhau thì là "by_me": bỏ chặn xong mới thấy phía bên kia."""
    blocker_ids = session.exec(
        select(UserBlock.user_id).where(UserBlock.pair_key == pair_key)
    ).all()
    if user_id in blocker_ids:
        return "by_me"
    return "by_them" if blocker_ids else "none"


def list_ids_in_blocks(session: Session, user_id: int) -> set[int]:
    """Người mình đã chặn và người đã chặn mình. Chỉ dùng để ẩn, không nói cho người dùng biết."""
    rows = session.exec(
        select(UserBlock.user_id, UserBlock.blocked_user_id).where(
            or_(col(UserBlock.user_id) == user_id, col(UserBlock.blocked_user_id) == user_id)
        )
    ).all()
    return {person_id for row in rows for person_id in row} - {user_id}
