"""Dòng báo trong cuộc trò chuyện: ai vừa thêm người, rời nhóm, ghim tin, ghi khoản chi.

Mỗi dòng là một `GroupMessage` có `activity`, nên tới trình duyệt, xếp thứ tự và theo phần lịch
sử được chia sẻ y như tin nhắn (ADR-0028). Câu chữ được viết lúc đọc, theo tên hiện tại và theo
người đang xem.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime
from typing import Literal

from sqlalchemy import ColumnElement, and_, or_
from sqlmodel import Session, col, select

from stoa_keep.core.clock import utc_now
from stoa_keep.core.users import User
from stoa_keep.modules.groups.models import GroupActivityPerson, GroupMessage, UserGroup

type ActivityKind = Literal[
    "group_created",
    "group_renamed",
    "avatar_changed",
    "avatar_removed",
    "lead_changed",
    "members_added",
    "member_left",
    "member_removed",
    "message_pinned",
    "message_unpinned",
    # Chỉ còn ở các dòng cũ: từ ADR-0040 emoji thuộc kho chung, không thuộc nhóm nào
    "emoji_added",
    "emoji_deleted",
    "expense_added",
    "expense_edited",
    "expense_deleted",
    "payment_undone",
    "payment_corrected",
    "debt_paid",
    "debt_received",
    "debts_offset",
]


def record_activity(
    session: Session,
    group: UserGroup,
    actor_id: int,
    kind: ActivityKind,
    *,
    people_ids: Iterable[int] = (),
    detail: str = "",
    about_message_id: int | None = None,
    expense_id: int | None = None,
    now: datetime | None = None,
) -> None:
    """Thêm một dòng báo. Nhóm phải đang được khóa; nơi gọi tự commit cùng việc vừa làm.

    `detail` là phần không suy ra được từ người và tin: số ngày chia sẻ, khoản chi, tên emoji.
    """
    group.last_revision += 1
    line = GroupMessage(
        user_id=actor_id,
        group_id=group.id,
        body=detail,
        activity=kind,
        about_message_id=about_message_id,
        expense_id=expense_id,
        created_revision=group.last_revision,
        changed_revision=group.last_revision,
        created_at=now or utc_now(),
    )
    session.add_all([group, line])
    session.flush()  # để có line.id
    session.add_all(
        GroupActivityPerson(message_id=line.id, user_id=person_id) for person_id in people_ids
    )


def counts_as_unread(user_id: int) -> ColumnElement[bool]:
    """Tin thường luôn tính. Dòng báo chỉ tính với người vừa được thêm vào nhóm."""
    return or_(
        col(GroupMessage.activity).is_(None),
        and_(
            col(GroupMessage.activity) == "members_added",
            select(GroupActivityPerson.id)
            .where(
                GroupActivityPerson.message_id == GroupMessage.id,
                GroupActivityPerson.user_id == user_id,
            )
            .correlate(GroupMessage)
            .exists(),
        ),
    )


def _join_names(names: list[str]) -> str:
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} và {names[-1]}"


def _sentence(line: GroupMessage, actor: str, people: str) -> str:
    detail = line.body
    someone = people or "một tài khoản đã xóa"
    match line.activity:
        case "group_created":
            return f"{actor} đã tạo nhóm"
        case "group_renamed":
            return f"{actor} đã đổi tên nhóm thành {detail}"
        case "avatar_changed":
            return f"{actor} đã đổi ảnh nhóm"
        case "avatar_removed":
            return f"{actor} đã gỡ ảnh nhóm"
        case "lead_changed":
            return f"{actor} đã trao vai trò trưởng nhóm cho {someone}"
        case "members_added":
            shared = {
                "": "",  # thêm ngay lúc tạo nhóm
                "0": ", không chia sẻ tin cũ",
                "all": " và chia sẻ toàn bộ tin cũ",
            }.get(detail, f" và chia sẻ tin {detail} ngày gần đây")
            return f"{actor} đã thêm {someone}{shared}"
        case "member_left":
            new_lead = f". Trưởng nhóm mới là {people}" if people else ""
            return f"{actor} đã rời nhóm{new_lead}"
        case "member_removed":
            return f"{actor} đã mời {someone} ra khỏi nhóm"
        case "message_pinned":
            return f"{actor} đã ghim một tin"
        case "message_unpinned":
            return f"{actor} đã bỏ ghim một tin"
        case "emoji_added":
            return f"{actor} đã thêm emoji :{detail}: cho nhóm"
        case "emoji_deleted":
            return f"{actor} đã xóa emoji {detail} của nhóm"
        case "expense_added":
            return f"{actor} đã thêm hóa đơn {detail}"
        case "expense_edited":
            return f"{actor} đã sửa hóa đơn {detail}"
        case "expense_deleted":
            return f"{actor} đã xóa hóa đơn {detail}"
        case "payment_undone":
            return f"{actor} đã hoàn tác lần trả {detail} với {someone}"
        case "payment_corrected":
            return f"{actor} đã nhận {detail} từ {someone}"
        case "debt_paid":
            return f"{actor} đã trả lại {someone} {detail}"
        case "debt_received":
            return f"{actor} đã nhận lại {detail} từ {someone}"
        case "debts_offset":
            return f"{actor} và {someone} đã trừ hết nợ cho nhau"
        case _:
            raise ValueError(f"Không có loại dòng báo {line.activity}")


def describe_activities(
    session: Session, viewer_id: int, rows: Iterable[tuple[GroupMessage, User]]
) -> dict[int, str]:
    """Câu của từng dòng báo trong `rows`, theo id; tin thường thì bỏ qua."""
    lines = [(message, actor) for message, actor in rows if message.activity]
    if not lines:
        return {}
    names: defaultdict[int, list[str]] = defaultdict(list)
    for line_id, person in session.exec(
        select(GroupActivityPerson.message_id, User)
        .join(User, col(User.id) == col(GroupActivityPerson.user_id))
        .where(col(GroupActivityPerson.message_id).in_([line.id for line, _ in lines]))
        .order_by(col(GroupActivityPerson.id))
    ).all():
        names[line_id].append("bạn" if person.id == viewer_id else person.shown_name)
    return {
        line.id: _sentence(
            line,
            "Bạn" if actor.id == viewer_id else actor.shown_name,
            _join_names(names[line.id]),
        )
        for line, actor in lines
    }
