"""Route của phần bạn bè, gắn vào router của module nên dùng chung cách đổi lỗi thành 404.

Mọi thao tác là form thường gửi POST rồi chuyển về trang bạn bè; `in-place.js` thay tại chỗ.
"""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlmodel import Session

from stoa_keep.core.auth import CurrentUser, DatabaseSession
from stoa_keep.core.login_throttle import LoginThrottle
from stoa_keep.core.people import list_people
from stoa_keep.core.people_search_limit import is_email_search_paused
from stoa_keep.core.push import send_push
from stoa_keep.core.users import User
from stoa_keep.modules.groups import friends
from stoa_keep.modules.groups.presence import list_presence
from stoa_keep.modules.groups.pushes import friend_accepted_push, friend_request_push
from stoa_keep.modules.groups.templating import templates

router = APIRouter(prefix="/friends")

# Một người mời cùng một người thì chỉ báo một lần mỗi ngày, để gửi rồi rút lời mời liên tục không
# làm máy người nhận kêu mãi. Lời mời vẫn nằm trên chuông
friend_request_push_throttle = LoginThrottle(max_failures=1, window=timedelta(days=1))


def _friends_page(
    request: Request, session: Session, user: User, find: str = "", error: str | None = None
) -> HTMLResponse:
    friendships = friends.list_friendships(session, user.id)
    return templates.TemplateResponse(
        request,
        "groups/friends.html",
        {
            "friendships": friendships,
            "blocked_people": friends.list_blocked_people(session, user.id),
            "find": find,
            "found_people": friends.find_new_friends(session, user.id, find),
            "is_email_search_paused": bool(find) and is_email_search_paused(session, user.id),
            "friend_request_count": len(friendships.received),
            "presence_by_user": list_presence(session, user.id),
            "error": error,
        },
        status_code=400 if error else 200,
    )


def queue_friend_push(
    background: BackgroundTasks, user: User, other_user_id: int, is_accepted: bool
) -> None:
    """Báo cho người kia: đã đồng ý kết bạn, hoặc có lời mời mới."""
    if is_accepted:
        background.add_task(send_push, [other_user_id], friend_accepted_push(user))
        return
    throttle_key = f"{user.id}:{other_user_id}"
    if friend_request_push_throttle.is_locked(throttle_key):
        return
    friend_request_push_throttle.record_failure(throttle_key)
    background.add_task(send_push, [other_user_id], friend_request_push(user))


def _send_request(
    session: Session, user: User, other_user_id: int, background: BackgroundTasks
) -> None:
    """Gửi lời mời, hoặc đồng ý nếu người kia đã mời mình, rồi báo cho người kia."""
    is_accepted = friends.send_friend_request(session, user.id, other_user_id)
    queue_friend_push(background, user, other_user_id, is_accepted)


@router.get("", response_class=HTMLResponse)
def friends_page(
    request: Request, user: CurrentUser, session: DatabaseSession, find: str = ""
) -> HTMLResponse:
    """Bạn bè, lời mời đang chờ; `?find=lan` tìm người để kết bạn."""
    return _friends_page(request, session, user, find)


@router.post("")
def send_friend_request(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    user_id: Annotated[int, Form()],
) -> Response:
    try:
        _send_request(session, user, user_id, background)
    except friends.FriendRequestNotSentError as error:
        return _friends_page(request, session, user, error=str(error))
    return RedirectResponse("/groups/friends", status_code=303)


@router.post("/partials/request", response_class=HTMLResponse)
def send_friend_request_in_place(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    user_id: Annotated[int, Form()],
) -> HTMLResponse:
    """Kết bạn từ kết quả tìm người, trả lại nút với trạng thái mới."""
    problem = None
    try:
        _send_request(session, user, user_id, background)
    except friends.FriendRequestNotSentError as error:
        problem = str(error)
    return templates.TemplateResponse(
        request,
        "groups/_befriend_button.html",
        {
            "person": list_people(session, [user_id])[0],
            "relations": friends.list_relations(session, user.id),
            "problem": problem,
        },
    )


@router.post("/{user_id}/accept")
def accept_friend_request(
    user_id: int, user: CurrentUser, session: DatabaseSession, background: BackgroundTasks
) -> RedirectResponse:
    friends.accept_friend_request(session, user.id, user_id)
    background.add_task(send_push, [user_id], friend_accepted_push(user))
    return RedirectResponse("/groups/friends", status_code=303)


@router.post("/{user_id}/remove")
def remove_friendship(
    user_id: int, user: CurrentUser, session: DatabaseSession
) -> RedirectResponse:
    """Từ chối, rút lời mời hoặc hủy kết bạn."""
    friends.remove_friendship(session, user.id, user_id)
    return RedirectResponse("/groups/friends", status_code=303)


@router.post("/blocks")
def block_person(
    user: CurrentUser, session: DatabaseSession, user_id: Annotated[int, Form()]
) -> RedirectResponse:
    friends.block_person(session, user.id, user_id)
    return RedirectResponse("/groups/friends", status_code=303)


@router.post("/{user_id}/unblock")
def unblock_person(user_id: int, user: CurrentUser, session: DatabaseSession) -> RedirectResponse:
    friends.unblock_person(session, user.id, user_id)
    return RedirectResponse("/groups/friends", status_code=303)
