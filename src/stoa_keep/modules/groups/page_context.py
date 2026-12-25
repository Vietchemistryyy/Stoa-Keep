"""Biến dùng chung cho các trang có danh sách chat, để router chính và router bạn bè cùng dùng."""

from sqlmodel import Session

from stoa_keep.core.clock import to_local, utc_now
from stoa_keep.core.people_search_limit import is_email_search_paused
from stoa_keep.core.users import User
from stoa_keep.modules.groups import conversations, friends
from stoa_keep.modules.groups.presence import list_presence


def message_context(user: User) -> dict[str, object]:
    """Biến mà `_message.html` cần để viết giờ gửi theo múi giờ của người xem."""
    return {
        "today": to_local(utc_now(), user.timezone).date(),
        "to_viewer_time": lambda moment: to_local(moment, user.timezone),
    }


def chat_list_context(
    session: Session, user: User, find: str = "", current_id: int | None = None
) -> dict[str, object]:
    """Biến mà `_chat_list.html` cần. `find` là chữ trong ô tìm, `current_id` là cuộc đang mở."""
    found, people = conversations.find_conversations(session, user.id, find, current_id)
    return {
        "conversations": found,
        "people": people,
        "relations": friends.list_relations(session, user.id) if people else {},
        "find": find,
        "is_email_search_paused": bool(find) and is_email_search_paused(session, user.id),
        "current_id": current_id,
        "friend_request_count": friends.count_received_requests(session, user.id),
        "presence_by_user": list_presence(session, user.id),
        **message_context(user),
    }
