"""Tìm người dùng khác theo email hoặc tên, để thêm vào nhóm hoặc nhắn riêng.

Mọi người đã đăng nhập tìm được nhau, nên kết quả chỉ có tên hiển thị và email đã che bớt.
"""

import unicodedata
from dataclasses import dataclass, replace
from datetime import datetime

from sqlmodel import Session, col, select

from stoa_keep.core.people_search_limit import is_email_search_paused, record_search_miss
from stoa_keep.core.users import User


@dataclass(frozen=True)
class Person:
    id: int
    name: str
    masked_email: str
    # Chỉ hiện ảnh cho bạn bè và người cùng chat; người lạ trong kết quả tìm kiếm chỉ có chữ cái đầu
    avatar_version: str | None


def mask_email(email: str, typed: str = "") -> str:
    """`minh.tran@gmail.com` thành `mi***@gmail.com`.

    `typed` là phần đầu email mà người tìm đã tự gõ đúng, nên được hiện lại để phân biệt hai người
    trùng tên: gõ `minh.t` thì thấy `minh.t***@gmail.com`. Gõ tới `@` thì hiện đủ.
    """
    name, _, domain = email.partition("@")
    if len(typed) > len(name):
        return email
    return f"{name[: max(len(typed), 2 if len(name) > 3 else 1)]}***@{domain}"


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


def find_people(
    session: Session,
    searcher_id: int,
    query: str,
    excluded_ids: set[int],
    now: datetime | None = None,
) -> list[Person]:
    """Tối đa 8 người có email bắt đầu bằng `query`, rồi tới người có tên chứa `query` (ADR-0046).

    Email cần từ 3 ký tự, tên từ 2 ký tự. `searcher_id` là người đang tìm: tìm hụt quá nhiều thì chỉ
    còn tìm được theo tên.

    So trong Python vì SQLite không bỏ dấu được. App chỉ có vài chục tài khoản; tới hàng nghìn thì
    cần cột tên không dấu có index.
    """
    typed_email = query.strip().lower()
    wanted = " ".join(without_accents(query).split())
    if len(wanted) < 2:
        return []
    users = session.exec(
        select(User.id, User.display_name, User.email).where(col(User.locked_at).is_(None))
    ).all()
    searches_email = len(typed_email) > 2 and not is_email_search_paused(session, searcher_id, now)
    email_matches = {
        user_id
        for user_id, _, email in users
        if searches_email and email.lower().startswith(typed_email)
    }
    matches = [
        (user_id not in email_matches, not name.startswith(wanted), name, user_id)
        for user_id, display_name, email in users
        if user_id not in excluded_ids
        and (
            wanted in (name := without_accents(display_name or email.partition("@")[0]))
            or user_id in email_matches
        )
    ]
    people = list_people(session, [user_id for *_, user_id in sorted(matches)[:8]])
    if searches_email and not people:
        record_search_miss(session, searcher_id, typed_email, now)
    emails = {user_id: email for user_id, _, email in users}
    return [
        replace(person, masked_email=mask_email(emails[person.id], typed_email))
        if person.id in email_matches
        else person
        for person in people
    ]
