"""Nhắc tên trong nhóm: "@Lan Anh" gọi một người, "@mọi người" gọi cả nhóm (ADR-0029).

Tin vẫn là chữ thường, nên gõ tay cũng nhắc được và chỗ nào đọc tin cũng hiểu. Ai được nhắc thì tìm
một lần lúc gửi rồi lưu lại, để về sau có người đổi tên hay rời nhóm thì tin cũ vẫn đúng.
"""

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import ColumnElement
from sqlmodel import Session, col, select

from stoa_keep.modules.groups.models import GroupMessage, GroupMessageMention


@dataclass(frozen=True)
class Mention:
    """Một chỗ nhắc tên trong tin; `text` gồm cả dấu @, đúng như người gửi gõ."""

    text: str
    is_me: bool
    user_id: int | None  # None khi là "@mọi người" hoặc hai người trùng tên


def _mention_pattern(names: Iterable[str]) -> re.Pattern[str]:
    """Tên dài đứng trước, để "@Lan Anh" không bị hiểu là "@Lan". Bỏ qua @ giữa địa chỉ email."""
    longest_first = sorted(names, key=len, reverse=True)
    return re.compile(
        rf"(?<![\w@])@({'|'.join(map(re.escape, longest_first))})(?!\w)", flags=re.IGNORECASE
    )


def find_mentions(body: str, names_by_user: dict[int, str]) -> dict[int, str]:
    """Id của người được nhắc và tên đã dùng để nhắc. Hai người trùng tên thì cả hai được nhắc."""
    if not names_by_user:
        return {}
    pattern = _mention_pattern([*names_by_user.values(), "mọi người"])
    called = {name.lower() for name in pattern.findall(body)}
    return {
        user_id: name if name.lower() in called else "mọi người"
        for user_id, name in names_by_user.items()
        if name.lower() in called or "mọi người" in called
    }


def list_mentions(session: Session, message_ids: list[int]) -> dict[int, dict[int, str]]:
    """Kết quả của `find_mentions` đã lưu, theo id tin."""
    mentions: defaultdict[int, dict[int, str]] = defaultdict(dict)
    for mention in session.exec(
        select(GroupMessageMention).where(col(GroupMessageMention.message_id).in_(message_ids))
    ).all():
        mentions[mention.message_id][mention.user_id] = mention.name
    return mentions


def split_mentions(text: str, mentioned: dict[int, str], viewer_id: int) -> list[str | Mention]:
    """Tách "@Lan Anh xem nhé" thành chỗ nhắc tên và chữ thường."""
    if not mentioned:
        return [text]
    my_name = mentioned.get(viewer_id, "").lower()
    user_ids_by_name: defaultdict[str, list[int]] = defaultdict(list)
    for user_id, name in mentioned.items():
        user_ids_by_name[name.lower()].append(user_id)
    parts: list[str | Mention] = []
    position = 0
    for match in _mention_pattern(set(mentioned.values())).finditer(text):
        if match.start() > position:
            parts.append(text[position : match.start()])
        name = match[1].lower()
        user_ids = user_ids_by_name[name]
        is_one_person = len(user_ids) == 1 and name != "mọi người"
        parts.append(
            Mention(match[0], name == my_name, user_id=user_ids[0] if is_one_person else None)
        )
        position = match.end()
    if position < len(text):
        parts.append(text[position:])
    return parts


def mentions_user(user_id: int) -> ColumnElement[bool]:
    """Điều kiện để truy vấn `GroupMessage` chỉ lấy tin có nhắc tới user này."""
    return (
        select(GroupMessageMention.id)
        .where(
            GroupMessageMention.message_id == GroupMessage.id,
            GroupMessageMention.user_id == user_id,
        )
        .correlate(GroupMessage)
        .exists()
    )
