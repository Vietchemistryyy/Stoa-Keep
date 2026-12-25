"""Tìm người dùng khác theo tên, để thêm vào nhóm hoặc nhắn riêng.

Mọi người đã đăng nhập tìm được nhau, nên kết quả chỉ có tên hiển thị và email đã che bớt.
"""

import unicodedata
from dataclasses import dataclass

from sqlmodel import Session, col, select

from stoa_keep.core.users import User


@dataclass(frozen=True)
class Person:
    id: int
    name: str
    masked_email: str
    # Chỉ hiện ảnh cho bạn bè và người cùng chat; người lạ trong kết quả tìm kiếm chỉ có chữ cái đầu
    avatar_version: str | None


def mask_email(email: str) -> str:
    """`minh.tran@gmail.com` thành `mi***@gmail.com`, đủ để phân biệt hai người trùng tên."""
    name, _, domain = email.partition("@")
    return f"{name[: 2 if len(name) > 3 else 1]}***@{domain}"


def without_accents(text: str) -> str:
    """Chữ thường không dấu, để gõ "huong" cũng thấy "Hương"."""
    letters = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(letter for letter in letters if not unicodedata.combining(letter))


def list_people(session: Session, person_ids: list[int]) -> list[Person]:
    """Theo đúng thứ tự `person_ids`; bỏ qua id không tồn tại hoặc tài khoản đang bị khóa."""
    users = session.exec(
        select(User).where(col(User.id).in_(person_ids), col(User.locked_at).is_(None))
    ).all()
    people = {
        user.id: Person(user.id, user.shown_name, mask_email(user.email), user.avatar_version)
        for user in users
    }
    return [people[person_id] for person_id in person_ids if person_id in people]


def find_people(session: Session, query: str, excluded_ids: set[int]) -> list[Person]:
    """Tối đa 8 người có tên chứa `query`, tên bắt đầu bằng `query` đứng trước.

    So trong Python vì SQLite không bỏ dấu được. App chỉ có vài chục tài khoản; tới hàng nghìn thì
    cần cột tên không dấu có index.
    """
    wanted = " ".join(without_accents(query).split())
    if len(wanted) < 2:
        return []
    users = session.exec(
        select(User.id, User.display_name, User.email).where(col(User.locked_at).is_(None))
    ).all()
    matches = [
        (not name.startswith(wanted), name, user_id)
        for user_id, display_name, email in users
        if user_id not in excluded_ids
        and wanted in (name := without_accents(display_name or email.partition("@")[0]))
    ]
    return list_people(session, [user_id for *_, user_id in sorted(matches)[:8]])
